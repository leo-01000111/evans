"""
What translated MATLAB runs against.
====================================
:mod:`.matlab` turns a script into Python that calls this module for every
operation whose MATLAB meaning differs from Python's. One :class:`Runtime`
lives in a console namespace as ``__ml__``.

Representation
--------------
* A **row vector** is a 1-D numpy array — that is what ``tf``, ``step`` and
  ``linspace`` take and return, so a vector built in MATLAB passes straight
  into the control layer. A column is ``(n, 1)``; a matrix is 2-D.
* A **scalar** is a Python number. Indexing one element out of an array gives
  a number back, not a 1×1 array, so it mixes freely with transfer functions.
* A **cell** is :class:`Cell` (a list); a **struct** is :class:`Struct` (a
  dict with attribute access); a struct array is :class:`StructArray`.
* ``end`` inside an index is a :class:`Deferred` — a value waiting for the
  length of the dimension it indexes.

Plots
-----
While a script runs, figures are collected rather than drawn, so ``hold on``,
``title`` and ``legend`` can amend the figure a plot command already made.
They are handed to the real figure sink when the script finishes.
"""

from __future__ import annotations

import copy
import fnmatch
import functools
import itertools
import math
import os
import re
import struct
import sys
import time
import types
import weakref
from collections.abc import Callable, Mapping
from operator import eq as operator_eq
from operator import ge as operator_ge
from operator import gt as operator_gt
from operator import le as operator_le
from operator import lt as operator_lt
from operator import ne as operator_ne
from typing import Any

import control as ctl
import numpy as np

from ..files import replacing
from ..numerics import (
    as_continuous,
    own_units,
    response_peak,
    round_half_away,
    to_ss,
    to_ss_response,
)
from . import api
from . import chars as _chars
from . import numtypes as _nt
from . import pages as _pages
from . import records as _records
from .figures import FigureSpec, check_windows
from .mfile import read_m

# ──────────────────────────────────────────────────────────────
#  Errors and control flow
# ──────────────────────────────────────────────────────────────

class MatlabError(Exception):
    """An ``error(...)`` raised by the script, or a MATLAB-style failure."""

    def __init__(self, message: str = "", identifier: str = "") -> None:
        super().__init__(message)
        self.identifier = identifier


def _expand_scalar_d(args: list) -> list:
    """``ss(A, B, C, 0)``: a scalar ``D`` stands for ``ny × nu`` of it."""
    B, C, D = args[1], args[2], args[3]
    try:
        if np.size(D) == 1 and not _is_lti(D):
            ny, nu = np.atleast_2d(C).shape[0], np.atleast_2d(B).shape[1]
            if (ny, nu) != (1, 1):
                return [*args[:3], np.full((ny, nu), np.asarray(D).item()),
                        *args[4:]]
    except (TypeError, ValueError, AttributeError):
        pass
    return args


def too_many_inputs() -> MatlabError:
    return MatlabError("Too many input arguments.", "MATLAB:TooManyInputs")


#: MATLAB's default RecursionLimit, and the words it fails with.
RECURSION_LIMIT = 500
RECURSION_MESSAGE = ("Maximum recursion limit of 500 reached. Evans does "
                     "not change this limit.")
#: Python frames to allow: a MATLAB call takes several of them.
_PYTHON_RECURSION = 12000


def friendly(exc: BaseException) -> tuple[str, str]:
    """
    ``(message, identifier)`` for an exception, in MATLAB's words where the
    Python error is one MATLAB has a name for: a call with the wrong number
    of inputs, or a parameter used that the caller never passed.
    """
    if isinstance(exc, MatlabError):
        return str(exc), exc.identifier or _builtin_identifier(str(exc))
    if isinstance(exc, NameError) and _matlab_frame(exc):
        # ``x = x + 1`` with no ``x`` yet: a variable of the translated
        # code, read before anything gave it a value.
        missing = re.search(r"variable '([^']+)'|name '([^']+)'", str(exc))
        if missing:
            name = user_name(missing.group(1) or missing.group(2))
            return (f"Unrecognized function or variable '{name}'.",
                    "MATLAB:UndefinedFunction")
    if isinstance(exc, RecursionError):
        return RECURSION_MESSAGE, "MATLAB:recursion:MaxRecursionLimit"
    capability = _capability_error(exc)
    if capability is not None:
        return capability
    if isinstance(exc, TypeError):
        text = str(exc)
        if "positional argument" in text and "<lambda>" in text:
            if "missing" in text:
                return "Not enough input arguments.", "MATLAB:minrhs"
            return "Too many input arguments.", "MATLAB:TooManyInputs"
        count = _argument_count_error(exc)
        if count is not None:
            return count
    if isinstance(exc, (TypeError, AttributeError, ValueError)):
        name = _missing_parameter(exc)
        if name is not None:
            return (f"Unrecognized function or variable '{name}'.",
                    "MATLAB:UndefinedFunction")
    if isinstance(exc, (TypeError, ValueError, OverflowError)):
        generic = _conversion_error(exc)
        if generic is not None:
            return generic
        if _top_level_only(exc):
            # Raised inside Evans's own code, called straight from the
            # typed line (no user function between): say it without the
            # Python text.
            kind = _conversion_kind(exc)
            if kind is not None:
                return kind[0], kind[1]
    known = _library_error(exc)
    if known is not None:
        return known
    if isinstance(exc, OSError) and exc.strerror and exc.filename:
        # The file asked for, not the temporary one written beside it.
        target = str(exc.filename).removesuffix(".part")
        return (f"Unable to open '{target}': {exc.strerror}.",
                "MATLAB:FileIO:UnableToOpen")
    model = _model_error(exc)
    if model is not None:
        return model
    late = _capability_error(exc, late=True)
    if late is not None:
        return late
    if isinstance(exc, (IndexError, KeyError, ValueError, TypeError,
                        AttributeError, ArithmeticError)):
        # A library function tripped over an argument it has no use for
        # (an empty array, a cell, a handle): say so in MATLAB's words
        # rather than showing Python's.
        frame = _library_frame(exc)
        if frame is not None:
            return (f"{frame.f_locals['name']}: Invalid input arguments.",
                    INVALID_VALUE)
    return str(exc), type(exc).__name__


MIMO_MESSAGE = ("This operation is not supported for MIMO models in Evans "
                "yet (it needs python-control's Slycot).")
_MODEL_ATTRIBUTES = ("zeros", "poles", "A", "B", "C", "D", "num", "den",
                     "dt", "ninputs", "noutputs", "nstates", "pole", "zero")


def _matlab_frame(exc: BaseException) -> bool:
    """Whether it was raised by translated MATLAB itself."""
    tb = exc.__traceback__
    while tb is not None and tb.tb_next is not None:
        tb = tb.tb_next
    return tb is not None and "__ml__" in tb.tb_frame.f_globals


def _top_level_only(exc: BaseException) -> bool:
    """True when the traceback holds exactly one frame of the user's own
    translated code (the typed statement) and the error was raised
    deeper, inside Evans (no function or handle of the user's ran after
    the library was entered)."""
    n, last = 0, ""
    tb = exc.__traceback__
    while tb is not None:
        name = tb.tb_frame.f_code.co_filename
        if name.startswith("<matlab"):
            n += 1
        last = name
        tb = tb.tb_next
    return n == 1 and not last.startswith("<")


def _capability_error(exc: BaseException,
                      late: bool = False) -> tuple[str, str] | None:
    """
    MATLAB-style words for what python-control cannot do (MIMO models
    without Slycot, improper transfer functions) and for an argument that
    is not a model where one is needed, so no Python class name or
    library text reaches the user.
    """
    text = str(exc)
    name = type(exc).__name__
    if late:
        return _late_capability_error(exc, text)
    if name == "ControlMIMONotImplemented" or (
            isinstance(exc, (NotImplementedError, ValueError))
            and re.search(r"MIMO|SISO|slycot|Slycot", text)) or (
            isinstance(exc, ValueError)
            and text.startswith("Margin sysdata must be")):
        return MIMO_MESSAGE, INVALID_VALUE
    if isinstance(exc, ValueError) and "must match sampling time" in text:
        return ("The time vector of a discrete-time model must be evenly "
                "spaced at the model's sample time.", INVALID_VALUE)
    if isinstance(exc, ValueError) and "non-proper" in text:
        return ("The model is improper (more zeros than poles), so it has "
                "no state-space form.", INVALID_VALUE)
    if isinstance(exc, TypeError) and re.search(
            r"TransferFunction|StateSpace|FrequencyResponseData", text):
        if "not supported between" in text or "unsupported operand" in text \
                or "can't multiply" in text or "float() argument" in text:
            return ("This operation is not defined for a model and an "
                    "operand of that type.", INVALID_TYPE)
    if isinstance(exc, TypeError) and re.search(
            r"must be an I/O system|must be a StateSpace|"
            r"inputs must be scalars or vectors|Can't convert given type to "
            r"TransferFunction|must be a linear system", text):
        return "The input must be a dynamic system model (tf, ss or zpk).", \
            INVALID_TYPE
    return None


def _late_capability_error(exc, text):
    m = re.match(r"'([\w.]+)' object has no attribute '(\w+)'$", text)
    if isinstance(exc, AttributeError) and m:
        if m.group(2) in ("A", "B", "C", "D"):
            return ("The input must be a state-space model; convert it "
                    "with ss(...).", INVALID_TYPE)
        if m.group(2) in _MODEL_ATTRIBUTES and m.group(1) not in (
                "TransferFunction", "StateSpace", "ZeroPoleGain"):
            return ("The input must be a dynamic system model (tf, ss or "
                    "zpk).", INVALID_TYPE)
    if "expected a transfer function" in text or text.startswith(
            "ss2tf(sys): sys must be"):
        return ("The input must be a dynamic system model (tf, ss or zpk).",
                INVALID_TYPE)
    if isinstance(exc, ValueError) and re.search(
            r"Parameter ``X0``: Wrong shape", text):
        return ("The initial state must have one entry per state of the "
                "model.", INVALID_VALUE)
    if (isinstance(exc, (ValueError, MemoryError))
            and "array is too big" in text) or isinstance(exc, MemoryError):
        return ("Out of memory. Try a smaller array.",
                "MATLAB:nomem")
    if isinstance(exc, OverflowError) and "too large to convert" in text:
        return ("Invalid value. The number is too large.", INVALID_VALUE)
    if isinstance(exc, IndexError) and text == "tuple index out of range" \
            and _top_level_only(exc):
        return "Not enough input arguments.", "MATLAB:minrhs"
    return None


_MULTIPLY = re.compile(r"A has (\d+) column\(s\).*B has (\d+) row\(s\)",
                       re.S)


_UFUNC_MODEL = re.compile(r"loop of ufunc does not support argument 0 of "
                          r"type (TransferFunction|StateSpace)")


def _model_error(exc: BaseException) -> tuple[str, str] | None:
    """
    MATLAB's words for what a model operation let out: python-control's
    messages for a mixed sample time, a size that does not fit, a zero
    denominator, and the errors Evans's own analysis code raises
    (``DiscreteError``, ``DesignError``...), which are written as sentences
    already and only need their Python class path left off.
    """
    text = str(exc)
    module = type(exc).__module__
    if module.startswith("evans.core") and type(exc).__name__.endswith(
            "Error") and text:
        return text, INVALID_VALUE
    if not isinstance(exc, (ValueError, TypeError)):
        return None
    m = _UFUNC_MODEL.search(text)
    if m:
        # exp(G), sin(G) ...: a model is no argument for an elementwise
        # function.
        frame = _library_frame(exc)
        name = frame.f_locals["name"] if frame is not None else (
            re.search(r"ufunc '(\w+)'", text) or [None, "this function"])[1]
        kind = "tf" if m.group(1) == "TransferFunction" else "ss"
        if name == "exp":
            return ("exp of a model is a time delay, and Evans has no exact "
                    "ones. Use pade(T, 3) for exp(-T*s).",
                    "MATLAB:UndefinedFunction")
        return (f"Undefined function '{name}' for input arguments of type "
                f"'{kind}'.", "MATLAB:UndefinedFunction")
    m = re.match(r"bad operand type for (\w+)\(\): '(TransferFunction|"
                 r"StateSpace)'", text)
    if m:
        return (f"Undefined function '{m.group(1)}' for input arguments of "
                f"type '{'tf' if m.group(2) == 'TransferFunction' else 'ss'}"
                f"'.", "MATLAB:UndefinedFunction")
    if text.startswith("Systems have incompatible timebases"):
        return "Sampling time mismatch between the models.", INVALID_VALUE
    if text.startswith("invalid timebase"):
        return ("The sample time must be a nonnegative number, or -1 for "
                "unspecified.", INVALID_VALUE)
    m = _MULTIPLY.search(text) if text.startswith("C = A * B") else None
    if m:
        return (f"Incompatible dimensions for the product of two models: "
                f"the left model has {m.group(1)} inputs but the right one "
                f"has {m.group(2)} outputs.", INVALID_VALUE)
    if "has a zero denominator" in text:
        return ("Cannot divide by a zero model: the denominator is "
                "zero.", INVALID_VALUE)
    if text.startswith("Not implemented for MIMO systems without slycot"):
        return ("This operation on a MIMO model is not supported in "
                "Evans.", INVALID_VALUE)
    return None


#: The identifiers MATLAB gives its own errors, by the start of the message:
#: ``switch e.identifier`` and ``strcmp(e.identifier, ...)`` rely on them.
_BUILTIN_IDS = (
    ("Index exceeds the number of array elements", "MATLAB:badsubscript"),
    ("Unrecognized field name", "MATLAB:nonExistentField"),
    ("Index exceeds array bounds", "MATLAB:badsubscript"),
    ("Array indices must be positive integers", "MATLAB:badsubscript"),
    ("Index in position", "MATLAB:badsubscript"),
    ("Arrays have incompatible sizes for this operation",
     "MATLAB:sizeDimensionsMustMatch"),
    ("Matrix dimensions must agree", "MATLAB:dimagree"),
    ("Incorrect dimensions for matrix multiplication", "MATLAB:innerdim"),
    ("Unrecognized function or variable", "MATLAB:UndefinedFunction"),
    ("Undefined function", "MATLAB:UndefinedFunction"),
    ("Not enough input arguments", "MATLAB:minrhs"),
    ("Too many input arguments", "MATLAB:TooManyInputs"),
    ("Too many output arguments", "MATLAB:maxlhs"),
    ("Dimensions of arrays being concatenated are not consistent",
     "MATLAB:catenate:dimensionMismatch"),
    ("Unable to perform assignment because the left and right sides have a "
     "different number of elements", "MATLAB:subsassignnumelmismatch"),
    ("Unable to perform assignment because the size of the left side",
     "MATLAB:subsassigndimmismatch"),
    ("Matrix must be square", "MATLAB:square"),
)


def _builtin_identifier(message: str) -> str:
    for start, identifier in _BUILTIN_IDS:
        if message.startswith(start):
            return identifier
    return ""


def _library_frame(exc: BaseException):
    """The frame of the innermost library call ``exc`` came out of, or
    ``None`` if there is none or the user's own code ran after it."""
    here = os.path.normcase(os.path.abspath(__file__))
    found = None
    tb = exc.__traceback__
    while tb is not None:
        code = tb.tb_frame.f_code
        if code.co_name == "call" and os.path.normcase(
                code.co_filename) == here:
            local = tb.tb_frame.f_locals
            if local.get("library") and isinstance(local.get("name"), str):
                found = tb.tb_frame
        elif code.co_filename.startswith("<"):
            found = None                 # the user's own code ran later
        tb = tb.tb_next
    return found


#: Errors from numpy and scipy that MATLAB has its own words for, when a
#: library function raised them: (start of the text, message, identifier).
_LIBRARY_WORDS = (
    (("operands could not be broadcast together",
      "shape mismatch: objects cannot be broadcast"),
     "Arrays have incompatible sizes for this operation.",
     "MATLAB:sizeDimensionsMustMatch"),
    (("Last 2 dimensions of the array must be square",),
     "Matrix must be square.", "MATLAB:square"),
    (("SVD did not converge",),
     "Input to SVD must not contain NaN or Inf.",
     "MATLAB:svd:matrixWithNaNInf"),
    (("Array must not contain infs or NaNs",),
     "Input to EIG must not contain NaN or Inf.",
     "MATLAB:eig:matrixWithNaNInf"),
    (("Incompatible dimensions", "solve: Input operand 1 has a mismatch"),
     "Matrix dimensions must agree.", "MATLAB:dimagree"),
    (("Input z must be at least a (2, 2) shaped array",),
     "Z must be at least a 2x2 matrix.", "MATLAB:contour:ZMustBeAtLeast2x2"),
)


def _library_error(exc: BaseException) -> tuple[str, str] | None:
    """
    MATLAB's words for a Python error a library function let out: a size
    mismatch or a non-square matrix from numpy, NaN given to an SVD, or an
    argument of a type the function has no use for (an attribute missing
    on it), which MATLAB calls an undefined function for that type.
    """
    if not isinstance(exc, (AttributeError, ValueError, TypeError)):
        return None
    frame = _library_frame(exc)
    if frame is None:
        return None
    if isinstance(exc, AttributeError):
        obj = getattr(exc, "obj", None)
        local = frame.f_locals
        given = tuple(local.get("args", ())) + tuple(
            local.get("typed_args", ()))
        if obj is None or not any(obj is a for a in given):
            return None
        lib = local["self"].lib
        return (f"Undefined function '{local['name']}' for input arguments "
                f"of type '{lib.f_class(obj)}'.", "MATLAB:UndefinedFunction")
    text = str(exc)
    for starts, message, identifier in _LIBRARY_WORDS:
        if text.startswith(starts):
            return message, identifier
    return None


#: The identifiers of :func:`_conversion_error`: a library function was
#: given an argument of a type (or value) it cannot use, and no more
#: precise message has been written for it yet.
INVALID_TYPE = "Evans:invalidInputType"
INVALID_VALUE = "Evans:invalidInputValue"
GENERIC_IDENTIFIERS = frozenset({INVALID_TYPE, INVALID_VALUE})

_NOT_NUMBER = re.compile(
    r"^(?:float|int|complex)\(\) (?:first )?argument must be .*, "
    r"not '(\w+)'$")
_NOT_INDEX = re.compile(r"^'(\w+)' object cannot be interpreted as an "
                        r"integer$")


def _conversion_kind(exc: BaseException) -> tuple[str, str] | None:
    """``(sentence, identifier)`` if ``exc`` is a failed conversion of an
    argument to a Python number, character or scalar."""
    text = str(exc)
    if isinstance(exc, OverflowError) or (
            isinstance(exc, ValueError)
            and text.startswith("Maximum allowed dimension exceeded")):
        if isinstance(exc, ValueError) or "index-sized" in text \
                or "too big to convert" in text:
            return ("Requested array exceeds the maximum possible variable "
                    "size.", "MATLAB:pmaxsize")
        return ("Invalid value. Argument is too large.", INVALID_VALUE)
    if isinstance(exc, ValueError) and text.startswith((
            "Invalid number of FFT data points", "order must be non-negative",
            "Format specifier missing precision")):
        return ("Invalid value. Argument must be a positive whole number.",
                INVALID_VALUE)
    if isinstance(exc, TypeError):
        if ("ufunc '" in text and "not supported for the input types" in text) \
                or text.startswith(("can't multiply sequence by non-int",
                                    "unsupported operand type(s)")):
            return ("Invalid data type. Argument must be numeric or "
                    "logical.", INVALID_TYPE)
        m = _NOT_NUMBER.match(text) or _NOT_INDEX.match(text)
        if m:
            kind = m.group(1)
            if kind == "complex":
                return ("Invalid data type. Argument must be real.",
                        INVALID_TYPE)
            if kind in ("float", "float64", "float32"):
                return ("Invalid value. Argument must be a whole number.",
                        INVALID_VALUE)
            if kind in ("str", "str_", "Str"):
                return ("Invalid data type. Argument must be numeric or "
                        "logical.", INVALID_TYPE)
            return ("Invalid data type. Argument must be numeric, char, "
                    "or logical.", INVALID_TYPE)
        if text.startswith(("only length-1 arrays can be converted",
                            "only 0-dimensional arrays can be converted")):
            return "Invalid size. Argument must be a scalar.", INVALID_VALUE
        if text.startswith("Cannot convert expression to float") or (
                "not supported between instances of 'str'" in text):
            return ("Invalid data type. Argument must be numeric or "
                    "logical.", INVALID_TYPE)
        return None
    if text.startswith(("could not convert string to float",
                        "invalid literal for int()",
                        "setting an array element with a sequence",
                        "Cannot convert expression to float")) or (
            "not supported between instances of 'str'" in text):
        return ("Invalid data type. Argument must be numeric or logical.",
                INVALID_TYPE)
    if text.startswith(("cannot convert float NaN to integer",
                        "cannot convert float infinity to integer")):
        return ("Invalid value. Argument must be a finite whole number.",
                INVALID_VALUE)
    if text.startswith("chr() arg not in range"):
        return ("Invalid value. Character codes must be whole numbers "
                "from 0 to 1114111.", INVALID_VALUE)
    return None


def _conversion_error(exc: BaseException) -> tuple[str, str] | None:
    """
    A conversion error raised inside a library function, in words that
    name it: ``zeros: Invalid data type. ...``. Only the library's own
    errors: if the user's translated code ran after the innermost library
    call (a function handle given to ``arrayfun``, say), the error is theirs
    and stays as it is.
    """
    kind = _conversion_kind(exc)
    if kind is None:
        return None
    frame = _library_frame(exc)
    if frame is None:
        return None
    return f"{frame.f_locals['name']}: {kind[0]}", kind[1]


_TOO_FEW = re.compile(r"\(\) missing \d+ required positional argument")
_TOO_MANY = re.compile(
    r"\(\) (takes (?:from )?(\d+) (?:to \d+ )?positional arguments? but "
    r"(\d+) (?:were|was) given|got multiple values for argument 'nargout')")
# The frames that only pass a MATLAB call's arguments on to a library
# function: a TypeError raised in one of them is the call's own, not a bug
# deeper inside the function.
_FORWARDERS = frozenset({"call", "method", "wrapper", "operator"})


def _argument_count_error(exc: BaseException) -> tuple[str, str] | None:
    """
    MATLAB's "Not enough/Too many input arguments." for a library function
    called with the wrong number of arguments: Python refuses the call
    before the function starts, so the deepest frame is the one forwarding
    the arguments.
    """
    text = str(exc)
    few, many = _TOO_FEW.search(text), _TOO_MANY.search(text)
    if not few and not many:
        return None
    tb = exc.__traceback__
    if tb is None:
        return None
    while tb.tb_next is not None:
        tb = tb.tb_next
    code = tb.tb_frame.f_code
    if code.co_name not in _FORWARDERS or not code.co_filename.startswith(
            os.path.dirname(os.path.abspath(__file__))):
        return None
    if few or (many.group(2) and int(many.group(3)) < int(many.group(2))):
        return "Not enough input arguments.", "MATLAB:minrhs"
    return "Too many input arguments.", "MATLAB:TooManyInputs"


def _missing_parameter(exc: BaseException) -> str | None:
    """
    The first parameter of a translated function the caller left out, if
    the failure happened inside one: a missing argument is ``None`` there.
    """
    found = None
    tb = exc.__traceback__
    while tb is not None:
        code = tb.tb_frame.f_code
        if code.co_filename.startswith("<") and code.co_argcount:
            local = tb.tb_frame.f_locals
            names = code.co_varnames[:code.co_argcount]
            nargin = local.get("nargin")
            if isinstance(nargin, int):
                for k, n in enumerate(names):
                    if k >= nargin and local.get(n, 0) is None                             and not n.startswith("_"):
                        found = n.removesuffix("_") if n.endswith("_")                             else n
                        break
        tb = tb.tb_next
    return found


class ScriptReturn(Exception):
    """``return`` at the top level of a script: stop, quietly."""


class MException:
    """What ``catch err`` binds: ``err.message`` and ``err.identifier``."""

    ml_class = "MException"

    def __init__(self, message: str, identifier: str = "") -> None:
        self.message = message
        self.identifier = identifier
        #: Evans keeps no stack: an empty 0×1 struct array, as MATLAB shows
        #: for an error raised at the prompt.
        self.stack = StructArray()
        self.stack.empty_dims = (0, 1)
        self.cause = Cell()
        self.cause.empty_dims = (0, 1)

    @classmethod
    def wrap(cls, exc: BaseException) -> MException:
        return cls(*friendly(exc))

    def throw(self):
        """``e.throw()``: raise the error."""
        raise MatlabError(self.message, self.identifier)

    rethrow = throw

    def getReport(self, *options) -> str:      # noqa: N802
        """The basic report: ``Error: message`` (Evans keeps no stack)."""
        return f"Error: {self.message}"

    def __repr__(self) -> str:
        return f"MException: {self.message}"


# ──────────────────────────────────────────────────────────────
#  Containers
# ──────────────────────────────────────────────────────────────

class Cell(list):
    """
    A MATLAB cell array. The elements are kept column by column, the order
    MATLAB's linear index ``c{k}`` reads them in, and ``rows`` gives the
    shape: ``{1,'a';2,'b'}`` is ``[1, 2, 'a', 'b']`` with ``rows = 2``.
    """

    #: Reachable from more than one place (see :func:`share`).
    _shared = False
    #: The full shape of an N-D cell (3 or more dimensions); ``dims`` and
    #: ``rows`` then describe the 2-D view with the trailing dimensions
    #: folded into the columns, which is what 2-D code sees.
    nd: tuple | None = None
    #: The shape of an empty cell that is not 0×0 (``cell(2, 0)``).
    empty_dims: tuple[int, int] | None = None

    def __init__(self, items=(), rows: int = 1) -> None:
        super().__init__(items)
        self.rows = rows

    @property
    def dims(self) -> tuple[int, int]:
        n = len(self)
        if not n and self.empty_dims is not None:
            return self.empty_dims
        if not n and self.nd is not None:       # cell(2, 0, 3): 2×0, as 2-D code sees it
            return (self.nd[0], math.prod(self.nd[1:]))
        if self.nd is not None and n and math.prod(self.nd) == n:
            return (self.nd[0], n // self.nd[0])
        if not n:
            return (0, 0)
        # A list method (append, extend) that broke the shape leaves a row.
        r = self.rows if self.rows > 0 and n % self.rows == 0 else 1
        return (r, n // r)

    def grid(self) -> list[list]:
        """The elements as rows of a table."""
        r, c = self.dims
        return [[self[i + j * r] for j in range(c)] for i in range(r)]

    @classmethod
    def from_grid(cls, grid: list[list]) -> Cell:
        grid = [row for row in grid if row]
        if not grid:
            return cls()
        if len({len(row) for row in grid}) > 1:
            raise MatlabError("Dimensions of arrays being concatenated are "
                              "not consistent.")
        return cls((row[j] for j in range(len(grid[0])) for row in grid),
                   rows=len(grid))

    def __repr__(self) -> str:
        r, c = self.dims
        if self.nd is not None and len(self) == math.prod(self.nd):
            return _nd_cell_text(self)
        if not len(self):
            return f"{r}×{c} empty cell array"
        lines = ("    " + "    ".join("{" + _cell_brief(v) + "}"
                                       for v in row)
                 for row in self.grid())
        return f"{r}×{c} cell array\n" + "\n".join(lines)


class Str(str):
    """
    A MATLAB string scalar, ``"abc"``: one element holding text. It is a
    ``str`` so every text function takes it, but it counts as one element,
    not one per character, and ``class`` says ``string``.
    """

    __slots__ = ()


class Missing(Str):
    """The ``<missing>`` string: what growing a string array pads with."""

    __slots__ = ()


class StrArray(Cell):
    """
    A string array of more than one element (``["a" "b"]``), kept like a cell
    of :class:`Str`. A cell to the functions that expect one; ``class`` says
    ``string``.
    """

    def __repr__(self) -> str:
        r, c = self.dims
        width = max((9 if isinstance(v, Missing) else len(v) + 2
                     for v in self), default=0)
        lines = ["    " + "    ".join(
            ("<missing>" if isinstance(v, Missing) else f'"{v}"').ljust(width)
            for v in row).rstrip()
                 for row in self.grid()]
        return f"  {r}×{c} string array\n\n" + "\n".join(lines)


class CharMatrix:
    """
    A char array of more than one row, ``['ab'; 'cd']``: the rows are
    equal-length strings. A one-row char array stays a plain ``str``.
    """

    __array_ufunc__ = None
    __hash__ = None
    ml_class = "char"

    def __init__(self, rows) -> None:
        self.rows = [str(r) for r in rows]

    def ml_shape(self) -> tuple[int, int]:
        return (len(self.rows), len(self.rows[0]) if self.rows else 0)

    def __len__(self) -> int:
        r, c = self.ml_shape()
        return r * c

    def __eq__(self, other):
        return isinstance(other, CharMatrix) and self.rows == other.rows

    def codes(self) -> np.ndarray:
        """The character codes as a 2-D double array."""
        return np.array([[ord(c) for c in row] for row in self.rows],
                        dtype=float).reshape(self.ml_shape())

    def map(self, fn) -> CharMatrix:
        return CharMatrix([fn(r) for r in self.rows])

    @staticmethod
    def _pick(arg, n):
        if arg is COLON or arg is None:
            return np.arange(n)
        return np.atleast_1d(Runtime._indices(None, arg, n))

    def __call__(self, *args, **_):
        r, c = self.ml_shape()
        codes = self.codes()
        if not args:
            return self
        if len(args) == 1:
            flat = codes.reshape(-1, order="F")
            if args[0] is COLON or args[0] is None:
                return _chars.to_chars(flat.reshape(-1, 1))
            idx = self._pick(args[0], flat.size)
            shape = _linear_result_shape(
                codes, _resolve(args[0], flat.size), idx.size)
            return _chars.to_chars(flat[idx].reshape(shape, order="F"))
        return _chars.to_chars(
            codes[np.ix_(self._pick(args[0], r), self._pick(args[1], c))])

    def __repr__(self) -> str:
        r, c = self.ml_shape()
        body = "\n".join(f"    '{row}'" for row in self.rows)
        return f"  {r}×{c} char array\n\n" + body


def _strarray(items, rows: int = 1):
    """A string array of ``items``, or a string scalar when there is one."""
    items = [v if isinstance(v, Str) else Str(v) for v in items]
    if len(items) == 1:
        return items[0]
    return StrArray(items, rows=rows)


def _is_text(x) -> bool:
    return isinstance(x, (str, StrArray))


class Struct(dict):
    """A struct: a dict whose fields are also attributes."""

    #: Reachable from more than one place (see :func:`share`). A class
    #: attribute, so reading it never reaches ``__getattr__``'s fields.
    _shared = False

    def __getattr__(self, name: str):
        try:
            return self[name]
        except KeyError:
            raise AttributeError(
                f"Unrecognized field name \"{name}\".") from None

    def __setattr__(self, name: str, value) -> None:
        self[name] = value

    def __repr__(self) -> str:
        if not self:
            return "struct with no fields."
        width = max(len(k) for k in self)
        return "\n".join(f"    {k:>{width}}: {_field_brief(v)}"
                         for k, v in self.items())


class StructArray(list):
    """
    A struct array: ``struct('a', {1; 2})``, or ``info(k) = stepinfo(...)``.
    Shaped as a :class:`Cell` is, its structs kept column by column.
    """

    _shared = False

    def __init__(self, items=(), rows: int = 1) -> None:
        super().__init__(items)
        self.rows = rows

    nd = None
    empty_dims = None
    dims = Cell.dims
    grid = Cell.grid
    from_grid = classmethod(Cell.from_grid.__func__)

    #: The field names an empty struct array still has: ``struct('a', {})``.
    fields: tuple = ()

    def __repr__(self) -> str:
        fields = list(self[0]) if self else list(self.fields)
        r, c = self.dims
        empty = "empty " if not self else ""
        if not fields:
            return f"{r}×{c} {empty}struct array with no fields."
        lines = [f"{r}×{c} {empty}struct array with fields:", ""]
        lines += [f"    {f}" for f in fields]
        return "\n".join(lines)


class InputParser:
    """
    ``inputParser``: a handle collecting how a function's arguments are
    checked. Required arguments come first, then optional positionals, then
    name-value pairs (and switches).
    """

    def __init__(self) -> None:
        self.FunctionName = ""
        self.CaseSensitive = False
        self.KeepUnmatched = False
        self.PartialMatching = True
        self.StructExpand = True
        self._required: list[tuple[str, Any]] = []
        self._optional: list[tuple[str, Any, Any]] = []
        self._named: list[tuple[str, Any, Any, bool]] = []   # + is_switch
        self.Results = Struct()
        self.Unmatched = Struct()
        self.UsingDefaults = Cell()

    @property
    def Parameters(self) -> Cell:                     # noqa: N802
        names = ([n for n, _ in self._required]
                 + [n for n, _, _ in self._optional]
                 + [n for n, _, _, _ in self._named])
        return Cell(names)

    def __repr__(self) -> str:
        flag = lambda v: str(v).lower()               # noqa: E731
        return "\n".join([
            "  inputParser with properties:", "",
            f"     CaseSensitive: {flag(self.CaseSensitive)}",
            f"      FunctionName: '{self.FunctionName}'",
            f"     KeepUnmatched: {flag(self.KeepUnmatched)}",
            f"   PartialMatching: {flag(self.PartialMatching)}",
            f"      StructExpand: {flag(self.StructExpand)}",
            f"        Parameters: {{{', '.join(self.Parameters)}}}", ""])

    # ── declaring ───────────────────────────────────────────────

    def _declare(self, name) -> str:
        if not isinstance(name, str) or not name.isidentifier():
            raise MatlabError("The argument name must be a valid "
                              "variable name.")
        if name in self.Parameters:
            raise MatlabError(f"The argument '{name}' has already been "
                              f"declared.")
        return name

    def addRequired(self, name, validator=None):      # noqa: N802
        if self._optional or self._named:
            raise MatlabError("Required arguments must be added before "
                              "optional and parameter arguments.")
        self._required.append((self._declare(name), validator))

    def addOptional(self, name, default, validator=None):   # noqa: N802
        if self._named:
            raise MatlabError("Optional arguments must be added before "
                              "parameter arguments.")
        self._optional.append((self._declare(name), default, validator))

    def addParameter(self, name, default, validator=None):  # noqa: N802
        self._named.append((self._declare(name), default, validator, False))

    addParamValue = addParameter                      # noqa: N815

    def addSwitch(self, name):                        # noqa: N802
        self._named.append((self._declare(name), False, None, True))

    # ── parsing ─────────────────────────────────────────────────

    def _fail(self, text: str,
              identifier: str = "MATLAB:InputParser:ArgumentFailedValidation"):
        prefix = f"{self.FunctionName}: " if self.FunctionName else ""
        raise MatlabError(prefix + text, identifier)

    def _check(self, name: str, value, validator) -> None:
        if validator is None:
            return
        try:
            ok = validator(value)
        except MatlabError as exc:
            self._fail(f"The value of '{name}' is invalid. {exc}")
        except (TypeError, ValueError, AttributeError) as exc:
            self._fail(f"The value of '{name}' is invalid. "
                       f"{friendly(exc)[0]}")
        if ok is None:
            return                 # validateattributes and friends: silent
        if isinstance(ok, np.ndarray):
            ok = bool(ok.size) and bool(np.all(ok))
        if not ok:
            text = getattr(validator, "_ml_text", None)
            if not text:
                text = getattr(validator, "__name__", "the validator")
                text = text[2:] if text.startswith("f_") else text
            self._fail(f"The value of '{name}' is invalid. It must "
                       f"satisfy the function: {text}.")

    def _name_match(self, arg) -> tuple | None:
        """The named parameter a text argument spells, if it spells one."""
        if not isinstance(arg, str):
            return None
        fold = (lambda t: t) if self.CaseSensitive else str.lower
        key = fold(arg)
        for entry in self._named:
            if fold(entry[0]) == key:
                return entry
        if self.PartialMatching and key:
            part = [e for e in self._named if fold(e[0]).startswith(key)]
            if len(part) == 1:
                return part[0]
        return None

    def parse(self, *args):
        args = list(args)
        results: dict[str, Any] = {}
        used: set[str] = set()
        if len(args) < len(self._required):
            self._fail("Not enough input arguments.", "MATLAB:minrhs")
        for name, validator in self._required:
            value = args.pop(0)
            self._check(name, value, validator)
            results[name] = value
        for name, _default, validator in self._optional:
            if not args:
                break
            value = args[0]
            if isinstance(value, str) and self._name_match(value):
                break                       # a parameter name, not a value
            if validator is not None and isinstance(value, str) \
                    and _elementwise_verdict(validator, value):
                break        # 'extra' > 0 tests each character: a name
            if validator is not None:
                try:
                    self._check(name, value, validator)
                except MatlabError:
                    if isinstance(value, str):
                        break               # text that is not this value
                    raise
            args.pop(0)
            results[name] = value
            used.add(name)
        if not self._named and not self.KeepUnmatched and args:
            self._fail("Too many input arguments.", "MATLAB:TooManyInputs")
        unmatched: dict[str, Any] = {}
        pairs: list[tuple[str, Any]] = []
        while args:
            head = args.pop(0)
            if isinstance(head, Mapping) and self.StructExpand:
                pairs.extend(head.items())
                continue
            if not isinstance(head, str):
                self._fail("Parameter names must be text, found a "
                           "value that is not.",
                           "MATLAB:InputParser:ParamMustBeChar")
            entry = self._name_match(head)
            if entry is not None and entry[3]:        # a switch
                pairs.append((entry[0], True))
                continue
            if not args:
                if entry is None and not self.KeepUnmatched:
                    self._fail(f"'{head}' is not a recognized parameter.",
                               "MATLAB:InputParser:UnmatchedParameter")
                self._fail(f"No value was provided for '{head}'.",
                           "MATLAB:InputParser:ParamMissingValue")
            pairs.append((head, args.pop(0)))
        for key, value in pairs:
            entry = self._name_match(key)
            if entry is None:
                if not self.KeepUnmatched:
                    self._fail(f"'{key}' is not a recognized parameter. "
                               f"See the inputParser's Parameters for the "
                               f"valid names.",
                               "MATLAB:InputParser:UnmatchedParameter")
                unmatched[key] = value
                continue
            name, _, validator, _ = entry
            self._check(name, value, validator)
            results[name] = value
            used.add(name)
        defaults = []
        for name, default, _ in self._optional:
            if name not in used:
                results[name] = default
                defaults.append(name)
        for name, default, _, _ in self._named:
            if name not in used:
                results[name] = default
                defaults.append(name)
        # MATLAB lists Results alphabetically, whatever order they came in.
        self.Results = Struct({k: results[k] for k in sorted(
            results, key=str.lower)})
        self.Unmatched = Struct(unmatched)
        self.UsingDefaults = Cell(defaults, rows=1)
        share(self.Results, self.Unmatched)


class MapObject:
    """
    ``containers.Map``: a handle, so every variable holding it sees a change.

    Keys are all text or all real numbers, kept in MATLAB's order (text by
    character code, numbers ascending).
    """

    _NUMERIC = ("double", "single", "int8", "uint8", "int16", "uint16",
                "int32", "uint32", "int64", "uint64")

    def __init__(self, key_type: str = "char", value_type: str = "any"):
        self.key_type = key_type
        self.value_type = value_type
        self.data: dict = {}

    @property
    def is_text(self) -> bool:
        return self.key_type == "char"

    @property
    def KeyType(self) -> str:                         # noqa: N802
        return self.key_type

    @property
    def ValueType(self) -> str:                       # noqa: N802
        return self.value_type

    @property
    def Count(self) -> np.uint64:                     # noqa: N802
        return np.uint64(len(self.data))

    def key(self, k):
        """``k`` as this map stores it, or an error saying why not."""
        if self.is_text:
            if not isinstance(k, str):
                raise MatlabError("Specified key type does not match the "
                                  "type of this container.")
            return k
        if isinstance(k, (str, Cell, bool)) or not _is_number(k):
            raise MatlabError("Specified key type does not match the "
                              "type of this container.")
        return float(k)

    def sorted_keys(self) -> list:
        return sorted(self.data)

    def get(self, k):
        k = self.key(k)
        if k not in self.data:
            raise MatlabError("The specified key is not present in this "
                              "container.")
        return self.data[k]

    def put(self, k, v) -> None:
        key = self.key(k)
        self._check_value(v)
        self.data[key] = v

    def _check_value(self, v) -> None:
        """A map with a ValueType only takes values of that kind."""
        t = self.value_type
        if t == "any":
            return
        bad = (not isinstance(v, str) if t == "char"
               else not isinstance(v, (bool, np.bool_)) if t == "logical"
               else (isinstance(v, (str, Cell, Mapping, MapObject))
                     or not (_is_number(v) or (isinstance(v, np.ndarray)
                                               and v.size == 1))))
        if bad:
            raise MatlabError("Specified value type does not match the "
                              "type of this container.")

    def __repr__(self) -> str:
        return "\n".join(["  Map with properties:", "",
                          f"        Count: {len(self.data)}",
                          f"      KeyType: {self.key_type}",
                          f"    ValueType: {self.value_type}", ""])

    # Methods reached as ``m.keys()``, ``m.isKey(k)``, ``m.remove(k)``.

    def keys(self):
        return Cell(self.sorted_keys() if self.is_text
                    else [_scalar(k) for k in self.sorted_keys()])

    def values(self, which=None):
        if which is None:
            return Cell([self.data[k] for k in self.sorted_keys()])
        if not isinstance(which, Cell):
            raise MatlabError("Input argument 'KeySet' must be a cell "
                              "array.")
        return Cell([self.get(k) for k in which])

    def isKey(self, k):                               # noqa: N802
        if isinstance(k, Cell):
            return np.array([self._has(x) for x in k], dtype=bool)
        return self._has(k)

    def _has(self, k) -> bool:
        try:
            return self.key(k) in self.data
        except MatlabError:
            return False

    def remove(self, k):
        for x in (k if isinstance(k, Cell) else [k]):
            if not self._has(x):
                raise MatlabError("The specified key is not present in "
                                  "this container.")
            del self.data[self.key(x)]
        return self

    def length(self) -> int:
        return len(self.data)

    def numel(self) -> int:
        return len(self.data)


_CONTAINERS = (Cell, Struct, StructArray)


def share(*values):
    """
    Mark cells and structs, and everything inside them, as shared.

    Cells and structs are values in MATLAB, so a write must not reach any
    other variable holding the same object. Copying at every write is safe
    but makes ``c{end+1} = k`` in a loop quadratic. Instead a value is
    marked when a second reference to it can appear — stored in a variable,
    bound to a parameter or a loop variable, captured by an anonymous
    function, put inside another container, kept as ``ans`` — and a write
    copies only a marked value (see ``Runtime.assign``). The copy is
    unmarked: the variable it is written back to is its only holder.

    The mark is deep, and stops at what is marked already: nothing inside a
    marked value is ever written in place, so everything inside it stays
    marked. A numeric array met on the way loses its owner (see
    :data:`_OWNED`). Returns the first value, so a store can wrap its right
    side.
    """
    stack = list(values)
    while stack:
        v = stack.pop()
        if isinstance(v, np.ndarray):
            if _OWNED:
                _disown(v)
        elif isinstance(v, _CONTAINERS):
            if v._shared:
                continue
            object.__setattr__(v, "_shared", True)
            stack.extend(v.values() if isinstance(v, Struct) else v)
        elif isinstance(v, _cls.ClassObject):
            if not v.cls.handle and not v._shared:     # a value: deep mark
                v._shared = True
                stack.extend(v.props.values())
        elif type(v) in (list, tuple):              # varargin, a capture
            stack.extend(v)
    return values[0] if values else None


# ── numeric arrays written in place ─────────────────────────────
#
# A cell or struct carries its own "shared" mark; an ndarray cannot, and NumPy
# views share memory (``b = a(:)``, ``a'`` and ``reshape(a, …)`` may all be
# views of ``a``). So ownership is tracked the other way round: a registry of
# the arrays a translated write may change in place.
#
# * Only ``Runtime.assign`` adds to it, and only an array it has just made
#   itself (the copy of a first write, a grown array) — so nothing else can
#   hold it or a view of it yet. It is keyed by the memory's owner (the root
#   of ``.base``), so a view anywhere of the same memory counts as a holder.
# * It holds weak references: an entry dies with its array, and a new array
#   that gets the same ``id`` is not taken for it.
# * Every place a second reference can appear removes the entry: ``share()``
#   (every plain store, parameters, loop variables, captures, ``ans``,
#   containers, a Python chunk's locals) disowns the root of each array it
#   meets, view or not. A call to a library function (other than the plain
#   arithmetic ones in ``_KEEPS_NOTHING``) or to any Python callable clears
#   the whole registry, since it may keep what it was given or read the
#   workspace. So do the start and end of each chunk of console input and
#   each turn the event loop gets mid-run (the tracer's poll and pause), for
#   whatever reads the workspace then (plots, the workspace pane, the
#   debugger, a model's parameters).
#
# Losing an entry only costs speed: the next write copies, and the copy is
# owned again. What this cannot see is a reference made behind the console's
# back while code runs — another thread reading the workspace mid-loop.

_OWNED: dict[int, weakref.ref] = {}


def _root(a: np.ndarray) -> np.ndarray:
    """The array that owns ``a``'s memory: ``a`` itself, or a view's base."""
    while isinstance(a.base, np.ndarray):
        a = a.base
    return a


def _owned(a) -> bool:
    """Whether a write may change ``a`` in place (see :data:`_OWNED`)."""
    if not isinstance(a, np.ndarray) or not a.flags.writeable:
        return False
    root = _root(a)
    ref = _OWNED.get(id(root))
    return ref is not None and ref() is root


def _disown(a: np.ndarray) -> None:
    _OWNED.pop(id(_root(a)), None)


def disown_all() -> None:
    """Forget every owned array: the next write to each copies it."""
    _OWNED.clear()


def _take(a) -> None:
    """Record ``a``, an array a write has just made, as owned."""
    if not isinstance(a, np.ndarray):
        return
    root = _root(a)
    if root.base is not None or not root.flags.writeable:
        return                          # memory from elsewhere: never ours
    key = id(root)

    def forget(ref, key=key):
        if _OWNED.get(key) is ref:
            del _OWNED[key]

    _OWNED[key] = weakref.ref(root, forget)


_REAL = (int, float, np.float64)


def _subscript(k, n: int) -> int:
    """``k``, a 1-based subscript, 0-based if it is a whole number within
    ``1..n``; else -1."""
    t = type(k)
    if t is int:
        return k - 1 if 1 <= k <= n else -1
    if (t is float or t is np.float64) and k.is_integer() and 1 <= k <= n:
        return int(k) - 1
    return -1


def _poke(a: np.ndarray, key: tuple, value) -> bool:
    """
    ``a(i) = v``, ``a(i, j) = v`` or ``a(i, j, k, …) = v`` written straight
    into ``a``, an owned double (or complex) array, when ``v`` is a real
    double scalar and every subscript a whole number inside ``a``: the loop
    filling a pre-allocated array. False, with ``a`` untouched, for anything
    else (growing, ``end``, ranges, logical or integer values …), which takes
    the general route.
    """
    if a.dtype != np.float64 and a.dtype != np.complex128:
        return False
    if type(value) not in _REAL or (type(value) is int
                                    and abs(value) > 2 ** 53):
        return False
    if len(key) == 1:
        i = _subscript(key[0], a.size)
        if i < 0:
            return False
        if a.ndim == 1:
            a[i] = value
        else:
            a[np.unravel_index(i, a.shape, order="F")] = value
        return True
    if len(key) == 2 and a.ndim == 1:               # a row: x(1, k)
        if _subscript(key[0], 1) != 0:
            return False
        key = key[1:]
    elif len(key) != a.ndim:
        return False
    at = tuple(_subscript(k, n) for k, n in zip(key, a.shape, strict=False))
    if min(at) < 0:
        return False
    a[at] = value
    return True


def _element(dt, value):
    """``value`` as one element of an array of dtype ``dt``, or None if it is
    not one of ``dt``'s own class (the fast growth paths take only those)."""
    t = type(value)
    if dt == np.float64 or dt == np.complex128:
        if t in _REAL and not (t is int and abs(value) > 2 ** 53):
            return value
        if t is complex and dt == np.complex128:
            return value
    if isinstance(value, np.generic) and value.dtype == dt:
        return value
    if dt == np.bool_ and t is bool:
        return value
    if isinstance(value, np.ndarray) and value.size == 1 \
            and value.dtype == dt:
        return value.reshape(-1)[0]
    return None


def _grow(a, key: tuple, value):
    """
    ``a(k) = v`` with ``k`` past the end of ``a``, an owned vector (a row, or a
    column of two or more), and ``v`` one element of ``a``'s own class: the
    loop that grows a result by one each time. The vector lives in a buffer
    with room to spare and ``a`` is a view of its first elements, so growing
    is a write (the buffer doubles when it is full) instead of a copy of the
    whole vector. The buffer is registered as owned like any array an
    assignment makes, so ``share()`` and the rest drop it the same way, and
    a second holder's write then copies the view. None, with ``a`` untouched,
    for anything else, which takes the general route.
    """
    if not isinstance(a, np.ndarray):
        return None
    column = a.ndim == 2 and a.shape[1] == 1 and a.shape[0] > 1
    if a.ndim != 1 and not column:
        return None
    n = a.shape[0]
    if len(key) == 1:
        k = _resolve(key[0], n)
    elif len(key) == 2 and not column and _subscript(
            _resolve(key[0], 1), 1) == 0:
        k = _resolve(key[1], n)
    elif len(key) == 2 and column and _subscript(
            _resolve(key[1], 1), 1) == 0:
        k = _resolve(key[0], n)             # a(k, 1) on a column
    else:
        return None
    t = type(k)
    if t is int:
        top = k
    elif (t is float or t is np.float64) and k.is_integer():
        top = int(k)
    else:
        return None
    if top <= n or top > 2 ** 40:
        return None
    dt = a.dtype
    x = _element(dt, value)
    if x is None:
        return None
    root = _root(a)
    buf = None
    if (root is not a and root.dtype == dt and root.ndim == a.ndim
            and root.shape[1:] == a.shape[1:] and root.flags.c_contiguous
            and a.__array_interface__["data"][0]
            == root.__array_interface__["data"][0]
            and root.shape[0] >= top):
        buf = root
    if buf is None:
        cap = root.shape[0] if (root is not a and root.ndim == a.ndim) else n
        buf = np.zeros((max(top, 2 * cap, 16),) + a.shape[1:], dtype=dt)
        buf[:n] = a
        _take(buf)
    out = buf[:top]
    out[n:top - 1] = 0
    out[top - 1] = x
    return out


def _grow_matrix(a, key: tuple, value):
    """
    ``A(end+1, :) = r`` or ``A(:, end+1) = c`` on an owned matrix (two
    dimensions, one or more of each), ``r`` or ``c`` an array of ``A``'s own
    class with one element per column (row), or per row (column), or a scalar.
    As in :func:`_grow`, ``A`` is a view of the first rows of a buffer with
    room to spare (C order, rows added) or of the first columns (Fortran
    order, columns added), so the append is a write, not a copy of ``A``.
    None, with ``A`` untouched, for anything else.
    """
    if not isinstance(a, np.ndarray) or a.ndim != 2 or a.size == 0 \
            or len(key) != 2:
        return None
    m, n = a.shape
    rows = key[1] is COLON
    if rows:
        top = _whole(_resolve(key[0], m))
        have, other = m, n
    elif key[0] is COLON:
        top = _whole(_resolve(key[1], n))
        have, other = n, m
    else:
        return None
    if top is None or top <= have or top * other > 2 ** 28:
        return None
    dt = a.dtype
    if isinstance(value, np.ndarray):
        if value.dtype != dt or value.size != other or value.ndim > 2 \
                or (value.ndim == 2 and 1 not in value.shape):
            return None
        x = value.reshape(-1)
    else:
        x = _element(dt, value)
        if x is None:
            return None
    root = _root(a)
    buf = None
    if (root is not a and root.dtype == dt and root.ndim == 2
            and a.__array_interface__["data"][0]
            == root.__array_interface__["data"][0]):
        if rows and root.shape[1] == n and root.flags.c_contiguous \
                and root.shape[0] >= top:
            buf = root
        elif not rows and root.shape[0] == m and root.flags.f_contiguous \
                and root.shape[1] >= top:
            buf = root
    if buf is None:
        cap = max(top, 2 * have, 16)
        buf = np.zeros((cap, n) if rows else (m, cap), dtype=dt,
                       order="C" if rows else "F")
        if rows:
            buf[:m] = a
        else:
            buf[:, :n] = a
        _take(buf)
    if rows:
        out = buf[:top]
        out[m:top - 1] = 0
        out[top - 1] = x
    else:
        out = buf[:, :top]
        out[:, n:top - 1] = 0
        out[:, top - 1] = x
    return out


def _whole(k):
    """``k`` as an int if it is a whole real scalar, else None."""
    t = type(k)
    if t is int:
        return k
    if (t is float or t is np.float64) and k.is_integer():
        return int(k)
    return None


def _own(obj):
    """A copy of a container to write into, unmarked (see :func:`share`)."""
    obj = copy.copy(obj)
    if isinstance(obj, _CONTAINERS):
        object.__setattr__(obj, "_shared", False)
    return obj


class Package:
    """A package folder: ``name.f`` is the file ``+name/f.m``."""

    def __init__(self, name: str, folders: list[str]) -> None:
        self.name, self.folders = name, folders

    def _ml_field(self, rt, name: str):
        for folder in self.folders:
            for ending in (".m", ".mlx"):
                path = os.path.join(folder, name + ending)
                if os.path.isfile(path):
                    return rt._file_function(name, path)
        inner = rt.package_folders(name, self.folders)
        if inner:
            return Package(f"{self.name}.{name}", inner)
        raise MatlabError(f"Unable to resolve the name "
                          f"'{self.name}.{name}'.")


class Table:
    """
    The base of every table (:class:`.tables.ColumnTable` and its
    timetable), so modules that cannot import :mod:`.tables` can still
    recognise one.
    """

    rows: Any
    columns: list[str]


#: Characters a table row may use before its columns wrap into a new block.
TABLE_WIDTH = 84


class PlotOptions:
    """
    ``bodeoptions`` and friends. Property names are case-insensitive, as
    MATLAB's are — ``opts.PhaseMatchingvalue`` sets ``PhaseMatchingValue``.
    """

    def __init__(self, kind: str, defaults: dict[str, Any]) -> None:
        object.__setattr__(self, "_kind", kind)
        object.__setattr__(self, "_values", dict(defaults))

    def _key(self, name: str) -> str:
        for key in self._values:
            if key.lower() == name.lower():
                return key
        return name

    def __getattr__(self, name: str):
        if name.startswith("_"):
            raise AttributeError(name)
        key = self._key(name)
        if key not in self._values:
            raise AttributeError(f"There is no {name} property on "
                                 f"{self._kind} options.")
        return self._values[key]

    def __setattr__(self, name: str, value) -> None:
        key = self._key(name)
        if self._kind == "stepData":
            # These change the numbers, so a misspelt name must not pass.
            if key not in self._values:
                raise MatlabError(f"stepDataOptions: there is no {name} "
                                  f"property.")
            if np.size(value) != 1 or not np.isfinite(float(
                    np.real(np.ravel(value)[0]))):
                raise MatlabError(f"stepDataOptions: {key} must be a finite "
                                  f"number.")
            value = float(np.real(np.ravel(value)[0]))
        self._values[key] = value

    def get(self, name: str, default=None):
        return self._values.get(self._key(name), default)

    def __repr__(self) -> str:
        width = max(len(k) for k in self._values)
        return "\n".join(f"    {k:>{width}}: {_brief(v)}"
                         for k, v in self._values.items())


_BODE_DEFAULTS = {
    "Title": "Bode Diagram", "XLabel": "Frequency", "YLabel": "",
    "Grid": "off", "FreqUnits": "rad/s", "FreqScale": "log",
    "MagUnits": "dB", "MagScale": "linear", "MagVisible": "on",
    "PhaseUnits": "deg", "PhaseVisible": "on", "PhaseWrapping": "off",
    "PhaseMatching": "off", "PhaseMatchingFreq": 0.0,
    "PhaseMatchingValue": 0.0, "XLim": None, "YLim": None,
}
_TIME_DEFAULTS = {"Title": "Step Response", "XLabel": "Time",
                  "YLabel": "Amplitude", "Grid": "off", "XLim": None,
                  "YLim": None}


# ──────────────────────────────────────────────────────────────
#  end, :, and deferred values
# ──────────────────────────────────────────────────────────────

class _Colon:
    def __repr__(self) -> str:
        return ":"


COLON = _Colon()


class Deferred:
    """A value that depends on the length of the dimension being indexed."""

    def __init__(self, fn: Callable[[int], Any]) -> None:
        self.fn = fn

    def resolve(self, n: int):
        return self.fn(n)

    def _combine(self, other, op, reverse=False):
        def fn(n):
            a, b = self.resolve(n), _resolve(other, n)
            return op(b, a) if reverse else op(a, b)
        return Deferred(fn)

    def __add__(self, o):  return self._combine(o, lambda a, b: a + b)
    def __radd__(self, o): return self._combine(o, lambda a, b: a + b, True)
    def __sub__(self, o):  return self._combine(o, lambda a, b: a - b)
    def __rsub__(self, o): return self._combine(o, lambda a, b: a - b, True)
    def __mul__(self, o):  return self._combine(o, lambda a, b: a * b)
    def __rmul__(self, o): return self._combine(o, lambda a, b: a * b, True)
    def __truediv__(self, o):
        return self._combine(o, lambda a, b: a / b)
    def __rtruediv__(self, o):
        return self._combine(o, lambda a, b: a / b, True)
    def __neg__(self):     return Deferred(lambda n: -self.resolve(n))


def End(_k: int = 0, _n: int = 1) -> Deferred:
    return Deferred(lambda n: n)


def _resolve(value, n: int):
    return value.resolve(n) if isinstance(value, Deferred) else value


def _any_deferred(*values) -> bool:
    return any(isinstance(v, Deferred) for v in values)


def _defer(fn, *values):
    return Deferred(lambda n: fn(*(_resolve(v, n) for v in values)))


# ──────────────────────────────────────────────────────────────
#  Shape helpers
# ──────────────────────────────────────────────────────────────

def _is_lti(x) -> bool:
    return isinstance(x, ctl.LTI)


def _is_sym(x) -> bool:
    """A symbolic value (:class:`.symbolic.Sym`), tested without importing."""
    return getattr(type(x), "_ml_sym", False)


def _is_number(x) -> bool:
    return isinstance(x, (int, float, complex, bool, np.number, np.bool_))


def _as_array(x) -> np.ndarray:
    if isinstance(x, np.ndarray):
        return x
    if x is None:
        return np.zeros((0, 0))
    return np.asarray(x)


def _as2d(x) -> np.ndarray:
    a = _as_array(x)
    if a.ndim == 0:
        return a.reshape(1, 1)
    if a.ndim == 1:
        return a.reshape(1, -1)
    if a.ndim > 2:                      # MATLAB's A(:,:) view of an N-D array
        return a.reshape(a.shape[0], -1, order="F")
    return a


def _normalise(a):
    """MATLAB-shaped result: 1×1 → scalar, 1×n → row (1-D)."""
    if not isinstance(a, np.ndarray):
        return a
    if a.ndim == 0 or a.size == 1 and a.ndim <= 2:
        if a.size != 1:
            return a
        v = a.reshape(-1)[0]
        # An object array (a symbolic matrix being indexed) holds the
        # element itself, not a numpy scalar.
        if isinstance(v, np.generic):
            return v if _nt.is_typed(v) else v.item()
        return v
    if a.ndim == 2 and a.shape[0] == 1 and a.shape[1]:
        return a.reshape(-1)            # a 1×0 stays 2-D: it is not 0×0
    return a


def _nd(a):
    """
    MATLAB-shaped result of an operation that may be N-D: trailing
    singleton dimensions drop (``2×3×1`` is ``2×3``), then the 2-D rules of
    :func:`_normalise` apply.
    """
    if isinstance(a, np.ndarray) and a.ndim > 2:
        shape = list(a.shape)
        while len(shape) > 2 and shape[-1] == 1:
            shape.pop()
        if len(shape) != a.ndim:
            a = a.reshape(shape)
    return _normalise(a)


def _dims_of(x) -> tuple[int, ...]:
    """The full MATLAB size of ``x``: two entries, or more for an N-D array."""
    if isinstance(x, (Cell, StructArray)) and x.nd is not None \
            and math.prod(x.nd) == len(x):
        return tuple(x.nd)
    if isinstance(x, np.ndarray) and x.ndim > 2:
        return tuple(x.shape)
    return tuple(_shape(x))


def _padded(x, n: int) -> np.ndarray:
    """``x`` as an array with ``n`` dimensions, padded with trailing 1s."""
    a = x if isinstance(x, np.ndarray) and x.ndim > 2 else _as2d(x)
    if a.ndim > n:
        raise MatlabError("Array has more dimensions than requested.")
    return a.reshape(a.shape + (1,) * (n - a.ndim))


def _size_text(dims) -> str:
    return "×".join(str(int(d)) for d in dims)


def _shape(x) -> tuple[int, int]:
    if x is None:
        return (0, 0)
    if isinstance(x, Str):
        return (1, 1)
    if isinstance(x, str):
        return (1 if x else 0, len(x))
    if isinstance(x, (Cell, StructArray)):
        return x.dims
    if isinstance(x, MapObject):
        return (len(x.data), 1)
    if isinstance(x, _cls.ClassObject):
        return (1, 1)
    if isinstance(x, (Struct, PlotOptions, Table)):
        return (len(x.rows), len(x.columns)) if isinstance(x, Table) \
            else (1, 1)
    if _is_lti(x):
        return (x.noutputs, x.ninputs)
    if hasattr(x, "ml_shape"):
        return x.ml_shape()
    if _is_sym(x):
        return x.shape
    a = _as_array(x)
    if a.ndim == 0:
        return (1, 1)
    if a.ndim == 1:
        return (1 if a.size else 0, a.size) if a.size else (0, 0)
    if a.ndim > 2:                      # N-D: the trailing sizes fold in
        return (a.shape[0], math.prod(a.shape[1:]))
    return (a.shape[0], a.shape[1])


def _numel(x) -> int:
    r, c = _shape(x)
    return r * c


def _is_0x0(x) -> bool:
    """``[]`` itself: the only empty a join skips whatever its neighbours."""
    return _shape(x) == (0, 0)


def _scalar(value):
    """A numpy scalar → a plain Python number; integral floats → int."""
    if isinstance(value, np.generic):
        if _nt.is_typed(value):
            return value
        value = value.item()
    if isinstance(value, float) and value.is_integer() and abs(value) < 2**53:
        return int(value)
    return value


def _float_array(values) -> np.ndarray:
    a = np.asarray(values)
    if a.dtype == bool:
        return a
    if np.iscomplexobj(a):
        return a.astype(complex)
    return a.astype(float)


def _no_nan(x) -> None:
    """A NaN has no truth value: MATLAB refuses to turn it into a logical."""
    if isinstance(x, (float, np.floating)):
        bad = x != x
    elif isinstance(x, np.ndarray) and x.dtype.kind in "fc":
        bad = bool(np.isnan(x).any())
    elif isinstance(x, complex):
        bad = x != x
    else:
        return
    if bad:
        raise MatlabError("NaN's cannot be converted to logicals.")


def _is_function(x) -> bool:
    return isinstance(x, (types.FunctionType, types.BuiltinFunctionType,
                          types.MethodType, np.ufunc)) \
        or getattr(x, "_ml_function", False)


# ──────────────────────────────────────────────────────────────
#  Display
# ──────────────────────────────────────────────────────────────

_FORMAT = {"long": False, "e": False, "mode": None}   # mode: bank rat hex g
_SCALE_HEAD = re.compile(r"^   1\.0e[+-]\d\d \*$")


def _number(v) -> str:
    if isinstance(v, (bool, np.bool_)):
        return "1" if v else "0"
    if isinstance(v, complex) or isinstance(v, np.complexfloating):
        re_, im = v.real, v.imag
        sign = "+" if im >= 0 else "-"
        if (not _FORMAT["mode"] and not _FORMAT["long"]
                and not _FORMAT["e"] and math.isfinite(re_)
                and math.isfinite(im) and not (
                    float(re_).is_integer() and float(im).is_integer())):
            # One format for both parts: -1.0000 + 0.0000i, not
            # -1 + 1.2246e-16i.
            big = max(abs(re_), abs(im))
            if 1e-3 <= big < 1e3:
                return f"{re_:.4f} {sign} {abs(im):.4f}i"
            return f"{re_:.4e} {sign} {abs(im):.4e}i"
        return f"{_number(re_)} {sign} {_number(abs(im))}i"
    if isinstance(v, np.integer):
        return str(int(v))
    single = isinstance(v, np.float32)
    v = float(v)
    if math.isnan(v):
        return "NaN"
    if math.isinf(v):
        return "Inf" if v > 0 else "-Inf"
    mode = _FORMAT["mode"]
    if mode == "hex":
        import struct
        return struct.pack(">f" if single else ">d", v).hex()
    if mode == "bank":
        return f"{v:.2f}"
    if mode == "rat":
        return _rat_text(v)
    if mode == "g":
        return f"{v:.{7 if single else 15}g}" if _FORMAT["long"] \
            else f"{v:.5g}"
    if v.is_integer() and abs(v) < 1e10 and not (_FORMAT["e"] and v):
        return str(int(v))
    if _FORMAT["long"]:
        digits = 7 if single else 15
        if _FORMAT["e"] or not (1e-3 <= abs(v) < 1e5):
            return f"{v:.{digits}e}"
        # 15 (single: 7) decimals up to 10, then the same digits in all.
        mag = int(math.floor(math.log10(abs(v)))) if abs(v) >= 10 else 0
        return f"{v:.{max(digits - mag, 0)}f}"
    if _FORMAT["e"]:
        return f"{v:.4e}"
    if 1e-3 <= abs(v) < 1e3:       # format short: 1234.5678 is 1.2346e+03
        return f"{v:.4f}"
    return f"{v:.4e}"


def _rat_text(v: float, tol: float | None = None) -> str:
    """``format rat``: the continued-fraction approximation, as ``p/q``."""
    if v == 0:
        return "0"
    tol = 1e-6 * abs(v) if tol is None else tol
    x, a = v, math.floor(v + 0.5)
    p0, q0, p1, q1 = 1, 0, a, 1
    frac = x - a
    while abs(v - p1 / q1) >= tol and frac != 0:
        x = 1 / frac
        a = math.floor(x + 0.5)
        frac = x - a
        p0, q0, p1, q1 = p1, q1, a * p1 + p0, a * q1 + q0
    if q1 < 0:
        p1, q1 = -p1, -q1
    return str(p1) if q1 == 1 else f"{p1}/{q1}"


def _handle_text(v) -> str:
    """A function handle as MATLAB prints it: ``@sin``, ``@(x)x+1``."""
    text = getattr(v, "_ml_text", None)
    if text:
        return str(text)
    owner = getattr(v, "__self__", None)
    name = (getattr(owner, "func_names", {}) or {}).get(
        id(getattr(v, "__func__", None))) or getattr(v, "__name__", "")
    if name == "wrapper" or not name:           # a library function's wrapper
        name = getattr(getattr(v, "__wrapped__", None), "__name__", name)
    return "@" + (name[2:] if name.startswith("f_") else name)


def _cell_brief(v) -> str:
    """What one cell shows between its braces: ``[1]``, ``'abc'``,
    ``2×2 double``, ``@sin``."""
    if isinstance(v, Str):
        return f'["{v}"]'
    if isinstance(v, str):
        return f"'{v}'"
    if _is_function(v):
        return _handle_text(v)
    if _is_number(v):
        return f"[{_number(v)}]"
    if isinstance(v, np.ndarray) and v.ndim == 2 and v.size > 1 \
            and min(v.shape) > 1 or (isinstance(v, np.ndarray)
                                     and v.ndim == 2 and v.shape[1] == 1
                                     and v.shape[0] > 1):
        cls = "logical" if v.dtype == bool else _nt.num_class(v) or "double"
        return f"{v.shape[0]}×{v.shape[1]} {cls}"
    if isinstance(v, StrArray):
        return f"{_size_text(_dims_of(v))} string"
    if isinstance(v, Cell):
        return f"{_size_text(_dims_of(v))} cell"
    text = _brief(v)
    # "[1×1 struct]", "[1×1 tf]": a cell shows the size and class bare.
    return text[1:-1] if re.fullmatch(r"\[\d+×\d+ [\w.]+\]", text) else text


def _field_brief(v) -> str:
    """A struct field's value on one line: an empty double is ``[]``."""
    if isinstance(v, np.ndarray) and v.shape == (0, 0) \
            and v.dtype.kind == "f":
        return "[]"
    return _brief(v)


def _brief(v) -> str:
    """One-line description, for cells, structs and tables."""
    if _is_function(v):
        return _handle_text(v)
    if isinstance(v, Str):
        return f'"{v}"'
    if isinstance(v, str):
        return f"'{v}'"
    if _is_number(v):
        return _number(v)
    if v is None:
        return "[]"
    if isinstance(v, StrArray):
        r, c = v.dims
        return f"[{r}×{c} string]"
    if isinstance(v, np.ndarray):
        if v.ndim > 2:
            return f"[{_size_text(v.shape)} double]"
        cls = "logical" if v.dtype == bool else _nt.num_class(v) or "double"
        if v.size == 0 and v.shape != (0, 0):
            return f"[{v.shape[0]}×{v.shape[1]} {cls}]"     # 1×0, 0×3
        if v.size <= 6 and (v.ndim < 2 or v.shape[0] == 1):
            return "[" + " ".join(_number(x) for x in v.ravel()) + "]"
        r, c = _shape(v)
        return f"[{r}×{c} {cls}]"
    if _is_lti(v):
        kind = "tf" if isinstance(v, ctl.TransferFunction) else "ss"
        return f"[1×1 {kind}]"
    if _is_sym(v):
        r, c = v.shape
        return str(v) if (r, c) == (1, 1) and len(str(v)) <= 30 \
            else f"[{r}×{c} sym]"
    if isinstance(v, Struct):
        return "[1×1 struct]"
    if isinstance(v, Cell):
        return f"{{{_size_text(_dims_of(v))} cell}}"
    if isinstance(v, _cls.ClassObject):
        return f"[1×1 {v.cls.name}]"
    if isinstance(v, CharMatrix):
        r, c = v.ml_shape()
        return f"[{r}×{c} char]"
    if isinstance(v, StructArray):
        r, c = v.dims
        return f"[{r}×{c} struct]"
    if isinstance(v, MapObject):
        return "[1×1 containers.Map]"
    kind = getattr(v, "ml_class", None)
    if kind in ("datetime", "duration"):
        r, c = _shape(v)
        return f"[{display(v)}]" if r * c == 1 else f"[{r}×{c} {kind}]"
    return type(v).__name__


def display(value) -> str:
    """How MATLAB shows a value after ``name =``."""
    if hasattr(value, "ml_class") and callable(value) \
            and type(value).__name__ == "Interpolant":
        return repr(value)
    if _is_function(value):
        return _handle_text(value)
    if isinstance(value, Str):
        return "<missing>" if isinstance(value, Missing) else f'"{value}"'
    if isinstance(value, (StrArray, CharMatrix)):
        return repr(value)
    if isinstance(value, str):
        return f"'{value}'"
    if _is_number(value):
        return _number(value)
    if isinstance(value, np.ndarray):
        if value.ndim > 2:
            return _nd_text(value)
        if value.size == 0:
            return "[]"
        if value.size == 1 and value.dtype.kind in "biufc" \
                and not isinstance(value, np.matrix):
            return display(value.reshape(-1)[0])    # a 1×1 is a scalar
        return _matrix_text(value)
    if value is None:
        return "[]"
    if _is_sym(value):
        return _symbolic.text(value)
    if _is_function(value) and getattr(value, "_ml_text", None):
        return value._ml_text
    if _records.is_record(value):
        return _records.record_text(value)
    return repr(value) if not _is_lti(value) else _system_text(value)


_ND_SHOWN = 2000            # elements of an N-D array printed before eliding


def _empty_text(a: np.ndarray) -> str:
    """``1×0 empty double row vector``: how MATLAB words an empty array."""
    cls = _nt.num_class(a) or _class_name(a)
    if a.ndim > 2:
        kind = "array"
    elif a.shape[0] == 1:
        kind = "row vector"
    elif a.shape[1] == 1:
        kind = "column vector"
    else:
        kind = "matrix"
    return f"{_size_text(a.shape)} empty {cls} {kind}"


def _nd_text(a: np.ndarray, name: str = "") -> str:
    """
    An N-D array as MATLAB prints it: one ``(:,:,k) =`` block per 2-D page,
    all in one column width. ``name`` goes before each page label
    (``ans(:,:,1) = …``); ``disp`` leaves it empty.
    """
    if a.size == 0:
        return f"  {_empty_text(a)}"
    if a.dtype == bool:
        a = a.astype(int)
    pages = math.prod(a.shape[2:])
    per_page = a.shape[0] * a.shape[1]
    shown = max(1, min(pages, _ND_SHOWN // max(per_page, 1)))
    width = max(len(_number(v)) for v in a.reshape(-1, order="F")[
        :shown * per_page]) + 3
    lines: list[str] = []
    for k in range(shown):
        sub = np.unravel_index(k, a.shape[2:], order="F")
        label = "(:,:," + ",".join(str(i + 1) for i in sub) + ")"
        page = a[(slice(None), slice(None)) + tuple(int(i) for i in sub)]
        text = _matrix_text(page, width=width)
        indent = "    " if name else ""
        lines += [f"{name}{label} =", ""]             + [indent + t for t in text.splitlines()] + [""]
        if k < shown - 1 or shown < pages:
            lines.append("")
    if shown < pages:
        lines.append(f"  … {pages - shown} more pages not shown "
                     f"({_size_text(a.shape)})")
    while lines and not lines[-1]:
        lines.pop()
    return "\n".join(lines)


def _class_name(a: np.ndarray) -> str:
    return "logical" if a.dtype == bool else "double"


def _nd_cell_text(c: Cell) -> str:
    """An N-D cell array: a header, then each 2-D page as a cell table."""
    dims = c.nd
    r, cols = dims[0], dims[1]
    lines = [f"{_size_text(dims)} cell array"]
    for k in range(math.prod(dims[2:])):
        sub = np.unravel_index(k, dims[2:], order="F")
        lines.append("(:,:," + ",".join(str(i + 1) for i in sub) + ")")
        for i in range(r):
            row = [c[i + j * r + k * r * cols] for j in range(cols)]
            lines.append("    {" + "    ".join(_brief(v) for v in row) + "}")
    return "\n".join(lines)


def _matrix_text(a: np.ndarray, max_columns: int = 10, width: int = 0) -> str:
    """
    Columns of right-aligned numbers, the way MATLAB lays out a matrix.

    A long row wraps into blocks headed ``Columns 1 through 10``, as MATLAB
    does; very long vectors show their ends with a count in between, since a
    thousand-element time vector helps nobody.
    """
    m = _as2d(a)
    if m.dtype == bool:
        m = m.astype(int)
    rows, cols = m.shape
    integer = _nt.is_int(m)
    suffix = _nt.num_class(m) or "double"
    shown_cols = list(range(cols))
    elided = None
    row_gap = col_gap = 0
    if rows * cols > 200:
        if rows == 1:
            shown_cols = list(range(5)) + list(range(cols - 5, cols))
            elided = cols - 10
        elif cols == 1:
            m = np.vstack([m[:5], m[-5:]])
            elided = rows - 10
            rows = m.shape[0]
        else:
            # A matrix with a huge side (a stereo audio signal is 1.3M×2):
            # show the corners only, or the console and live scripts choke
            # on millions of lines.
            full_rows, full_cols = rows, cols
            if rows > 10:
                m = np.vstack([m[:5], m[-5:]])
                row_gap = full_rows - 10
                rows = m.shape[0]
            if cols > 100:
                keep = list(range(5)) + list(range(cols - 5, cols))
                m = m[:, keep]
                col_gap = full_cols - 10
                shown_cols = list(range(m.shape[1]))
    # A matrix with any fractional entry prints every nonzero entry with its
    # decimals (1.5000 2.0000); only an exact zero stays bare.
    fractional = (m.dtype.kind == "f"
                  and bool(np.any(np.isfinite(m) & (m != np.round(m)))))
    scale_head = ""
    if fractional and not _FORMAT["e"] and _FORMAT["mode"] != "g" \
            and m.dtype == np.float64:
        finite = np.abs(m[np.isfinite(m)])
        if finite.size and finite.max() >= 1000:
            # format short: a common scale factor, "1.0e+03 *".
            power = int(math.floor(math.log10(finite.max())))
            m = m / 10.0 ** power
            scale_head = f"   1.0e{power:+03d} *"

    def entry(v) -> str:
        if (fractional and v != 0 and np.isfinite(v) and v == round(v)
                and abs(v) < 1e5):
            if _FORMAT["e"]:
                return _number(v)
            if _FORMAT["long"]:
                # 1 beside 2.5 is 1.000000000000000: every entry the same
                digits = 7 if m.dtype == np.float32 else 15
                mag = int(math.floor(math.log10(abs(v)))) if abs(v) >= 10 \
                    else 0
                return f"{float(v):.{max(digits - mag, 0)}f}"
            return f"{float(v):.4f}"
        if scale_head and np.isfinite(v):
            # format long keeps its 15 digits under the common factor.
            return f"{float(v):.{15 if _FORMAT['long'] else 4}f}"
        return _number(v)

    cells = [[entry(m[r, c]) for c in shown_cols] for r in range(rows)]
    if (m.dtype == np.float64 and not scale_head and not _FORMAT["e"]
            and not _FORMAT["mode"] and not _FORMAT["long"]
            and any("e" in x for row in cells for x in row)):
        # One format for the whole matrix: a small or huge entry puts
        # every nonzero entry in e-notation.
        cells = [[f"{float(m[r, c]):.4e}" if np.isfinite(m[r, c])
                  and m[r, c] != 0 else x
                  for c, x in zip(shown_cols, row, strict=True)]
                 for r, row in enumerate(cells)]
    width = max(width, max(len(x) for row in cells for x in row)
                + (2 if integer else 3))
    lines = []
    if rows == 1 and elided:
        head = "".join(x.rjust(width) for x in cells[0][:5])
        tail = "".join(x.rjust(width) for x in cells[0][5:])
        return f"{head}   … {elided} more …{tail}\n\n  (1×{cols} {suffix})"
    if elided:
        body = ["".join(x.rjust(width) for x in row) for row in cells]
        return "\n".join(body[:5] + [f"   … {elided} more …"] + body[5:]
                         + ["", f"  ({rows + elided}×1 {suffix})"])
    for start in range(0, len(shown_cols), max_columns):
        block = range(start, min(start + max_columns, len(shown_cols)))
        if len(shown_cols) > max_columns:
            last = block[-1] + 1
            label = (f"Column {last}" if len(block) == 1 else
                     f"Columns {block[0] + 1} through {last}")
            lines += [f"  {label}", ""]
        body = ["".join(cells[r][c].rjust(width) for c in block)
                for r in range(rows)]
        if row_gap:
            body.insert(5, f"   … {row_gap} more rows …")
        lines += body
        if start + max_columns < len(shown_cols):
            lines.append("")
    if scale_head:
        lines = [scale_head, ""] + lines
    if row_gap or col_gap:
        note = f"  ({full_rows}×{full_cols} {suffix}"
        if col_gap:
            note += f", {col_gap} more columns not shown"
        lines += ["", note + ")"]
    return "\n".join(lines)


def _system_text(sys) -> str:
    """A system as MATLAB prints it: the model, then what kind it is."""
    lines = _ss_lines(sys) if isinstance(sys, ctl.StateSpace)         else _tf_lines(sys)
    dt = getattr(sys, "dt", 0)
    gain = _static_gain_value(sys)
    if gain is not None and not dt:
        return f"{_number(gain)}\n\nStatic gain."
    kind = ("transfer function" if isinstance(sys, ctl.TransferFunction)
            else "state-space model")
    if dt:
        # dt = True or -1 is "discrete, sample time unspecified".
        unspecified = dt is True or dt == -1
        footer = [f"Sample time: {'unspecified' if unspecified else _number(dt) + ' seconds'}",
                  f"Discrete-time {kind}."]
    else:
        footer = [f"Continuous-time {kind}."]
    return "\n".join(lines + [""] + footer)


def _static_gain_value(sys):
    """The gain of a SISO model with no dynamics, else None."""
    if sys.ninputs != 1 or sys.noutputs != 1:
        return None
    if isinstance(sys, ctl.StateSpace):
        return float(np.asarray(sys.D).reshape(-1)[0]) \
            if sys.nstates == 0 else None
    num = np.trim_zeros(np.asarray(sys.num[0][0], float), "f")
    den = np.trim_zeros(np.asarray(sys.den[0][0], float), "f")
    if len(den) == 1 and len(num) <= 1:
        return float(num[0] / den[0]) if len(num) else 0.0
    return None


def _tf_lines(sys) -> list[str]:
    lines = [line for line in str(sys).splitlines()
             if not line.startswith("<")
             and not re.match(r"\s*(Inputs|Outputs|States) \(", line)
             and not re.match(r"\s*dt = ", line)]
    var = getattr(sys, "_evans_variable", None)
    if var and var != ("z" if sys.dt else "s"):
        lines = [re.sub(r"(?<![A-Za-z])[sz](?![A-Za-z])", var, line)
                 if not line.lstrip().startswith(("Input", "Output"))
                 else line for line in lines]
    while lines and not lines[0].strip():
        lines.pop(0)
    while lines and not lines[-1].strip():
        lines.pop()
    ins, outs = _channel_names(sys, "input"), _channel_names(sys, "output")
    if any(ins) or any(outs):
        # Named channels head each block, as MATLAB prints them.
        def head(i: int, o: int) -> str:
            return (f'From input "{ins[i] or f"{i + 1}"}" to output '
                    f'"{outs[o] or f"{o + 1}"}":')
        if sys.ninputs == 1 and sys.noutputs == 1:
            lines = [head(0, 0), *lines]
        else:
            lines = [
                head(int(m.group(1)) - 1, int(m.group(2)) - 1)
                if (m := re.fullmatch(r"\s*Input (\d+) to output (\d+):",
                                      line)) else line for line in lines]
    return lines


def _channel_names(sys, kind: str) -> list[str]:
    """The names given to a system's inputs or outputs; python-control's
    own defaults (``u[0]``, ``y[0]``) are no name."""
    labels = list(getattr(sys, f"{kind}_labels", None) or [])
    n = sys.ninputs if kind == "input" else sys.noutputs
    names = ["" if re.fullmatch(r"[uyx]\[\d+\]", str(k)) else str(k)
             for k in labels]
    return (names + [""] * n)[:n]


def _ss_lines(sys) -> list[str]:
    """``A``, ``B``, ``C``, ``D`` as MATLAB labels them: rows and columns
    named ``x1..``, ``u1..``, ``y1..``."""
    nx, nu, ny = sys.nstates, sys.ninputs, sys.noutputs
    named = _channel_names(sys, "input"), _channel_names(sys, "output")
    states = [("" if re.fullmatch(r"x\[\d+\]", str(k)) else str(k))
              for k in (getattr(sys, "state_labels", None) or [])]
    states = (states + [""] * nx)[:nx]
    xs = [states[i] or f"x{i + 1}" for i in range(nx)]
    us = [named[0][i] or f"u{i + 1}" for i in range(nu)]
    ys = [named[1][i] or f"y{i + 1}" for i in range(ny)]
    out: list[str] = []
    for name, mat, rows, cols in (("A", sys.A, xs, xs), ("B", sys.B, xs, us),
                                  ("C", sys.C, ys, xs), ("D", sys.D, ys, us)):
        if nx == 0 and name != "D":
            continue
        m = np.asarray(mat).reshape(len(rows), len(cols))
        cells = [[_number(v) for v in row] for row in m]
        rw = max(len(r) for r in rows)
        cw = max([len(c) for c in cols]
                 + [len(x) for row in cells for x in row]) + 2
        out.append(f"{name} =")
        out.append(" " * (rw + 3) + "".join(c.rjust(cw) for c in cols))
        for r, row in zip(rows, cells, strict=True):
            out.append("   " + r.ljust(rw) + "".join(x.rjust(cw) for x in row))
        out.append("")
    while out and not out[-1].strip():
        out.pop()
    return out


# ──────────────────────────────────────────────────────────────
#  Figures
# ──────────────────────────────────────────────────────────────

class Figures:
    """
    Plot requests made during one script run, open to amendment.

    ``subplot`` makes a figure of kind ``"subplot"`` whose
    ``extra["panes"]`` lists the axes laid out in it — each a dict of the
    grid it was placed on (``rows``, ``cols``), the cells it covers
    (``cells``, 1-based like MATLAB's ``p``) and the ordinary
    :class:`FigureSpec` drawn there (``spec``). While a pane is selected, a
    plot command lands in it rather than opening a figure of its own.
    ``tiledlayout`` makes the same kind of figure, with ``extra["tiles"]``
    saying how ``nexttile`` fills it.

    The prompt keeps one :class:`Figures` from line to line, so a ``title``
    typed after a ``plot`` reaches it. Reading :attr:`current` marks the
    figure it belongs to as *touched*; at the end of a run the figures
    already drawn and touched are sent again, and the figure area redraws
    them in place (see :meth:`to_draw`).
    """

    def __init__(self) -> None:
        self.specs: list[FigureSpec] = []
        self._current: FigureSpec | None = None
        self.hold = False
        self.close_requested = False
        #: Figures ``close(n)`` shut that the figure area may still show;
        #: the interpreter hands them over at the end of the run.
        self.closed: list[FigureSpec] = []
        #: The number the next new figure gets, once ``figure(n)`` named one
        #: that is not open (else it takes the lowest free number).
        self.pending: int | None = None
        #: A figure ``figure(n)`` or ``clf`` made current: the next plot
        #: replaces what is in it rather than opening another.
        self._reuse: FigureSpec | None = None
        #: The figure the figure area had selected when the last run ended.
        self.seen: FigureSpec | None = None
        self.grid: FigureSpec | None = None
        self.pane: dict | None = None
        #: ``colororder`` and ``colormap`` as set for the figure, handed to
        #: each new axes in it until ``figure`` starts another.
        self.colororder: list[str] | None = None
        self.colormap: np.ndarray | None = None
        #: What the last plot call added: traces, and (key, entry) pairs
        #: for texts and reference lines. Handles are made from it.
        self.drawn: list = []
        #: Figure properties a script set that draw nothing, by number.
        self.properties: dict[int, dict] = {}
        #: Figures already handed to the sink, and those touched since.
        self._shown: set[int] = set()
        self._touched: set[int] = set()

    @property
    def current(self) -> FigureSpec | None:
        """The current axes. Reading it marks its figure as touched."""
        self.touch()
        return self._current

    def touch(self, owner: FigureSpec | None = None) -> None:
        """Mark a figure (else the current one) as amended, to draw again."""
        if owner is None:
            owner = self.grid if self.grid is not None else self._current
        if owner is not None:
            self._touched.add(id(owner))

    @current.setter
    def current(self, spec: FigureSpec | None) -> None:
        self._current = spec

    def collect(self, spec: FigureSpec, add: bool = False) -> FigureSpec:
        """
        Put a plot on the current axes: replacing what is there, or added to
        it under ``hold on`` — or with ``add``, as ``patch``, ``text`` and
        the other primitives always are.
        """
        check_windows()
        if (self.grid is not None and self.grid.extra.get("channels")
                and not (self.hold or add)):
            self.clear_current()    # step(G)'s panels are one plot together
        cur = self._current
        self.drawn += spec.traces
        if self.colororder and "colororder" not in spec.extra:
            spec.extra["colororder"] = list(self.colororder)
        if self.colormap is not None and "colormap" not in spec.extra:
            spec.extra["colormap"] = self.colormap
        if cur is not None and cur.extra.get("yyaxis") and spec.kind == "xy":
            side = cur.extra.get("side", "left")
            for trace in spec.traces:
                trace.props["side"] = side
            if not (self.hold or add):
                cur.traces = [t for t in cur.traces
                              if t.props.get("side", "left") != side]
            cur.traces.extend(spec.traces)
            self._merge_extra(cur, spec)
            self.touch()
            return cur
        if cur is not None and (add or self.hold and (
                cur.kind == spec.kind or not cur.traces)):
            if not cur.traces:
                cur.kind, cur.title = spec.kind, cur.title or spec.title
                cur.xlabel = cur.xlabel or spec.xlabel
                cur.ylabel = cur.ylabel or spec.ylabel
            cur.traces.extend(spec.traces)
            self._merge_extra(cur, spec)
            self.touch()
            return cur
        if self.pane is not None:
            # A new plot in a subplot replaces what that axes showed.
            self.pane["spec"] = spec
        elif (not self.hold and self._reuse is not None
                and cur is self._reuse and self.grid is None):
            # The figure ``figure(n)`` went back to: plot over it.
            cur.kind, cur.title = spec.kind, spec.title
            cur.xlabel, cur.ylabel = spec.xlabel, spec.ylabel
            cur.traces, cur.extra = spec.traces, spec.extra
            self.touch()
            return cur
        else:
            self._add(spec)
        self._current = spec
        self.touch()
        return spec

    # ── numbers ─────────────────────────────────────────────────

    def free_number(self) -> int:
        """The lowest figure number nothing open has."""
        taken = {s.number for s in self.specs}
        return next(n for n in range(1, len(taken) + 2) if n not in taken)

    def next_number(self) -> int:
        """The number the next new figure will get."""
        if self.pending is not None:
            return self.pending
        return self.free_number()

    def _add(self, spec: FigureSpec) -> None:
        check_windows()
        spec.number = self.next_number()
        self.pending = None
        self.specs.append(spec)

    def number_of(self, spec: FigureSpec | None) -> int:
        """A figure's number; for none yet, the one it would get."""
        if spec is not None and spec.number:
            return spec.number
        return self.next_number()

    def has(self, spec: FigureSpec) -> bool:
        """Whether this figure is open (by identity: specs hold arrays)."""
        return any(s is spec for s in self.specs)

    def find(self, number: int) -> FigureSpec | None:
        """The open figure with this number, if any."""
        return next((s for s in self.specs if s.number == number), None)

    def go_to(self, number: int) -> None:
        """
        ``figure(n)``: make figure ``n`` current, or if it is not open,
        arrange for the next plot to open it with that number.
        """
        spec = self.find(number)
        if spec is None:
            self.new()
            self.pending = number
        else:
            self.select_spec(spec)

    def select_spec(self, spec: FigureSpec, touch: bool = True) -> None:
        """Make an open figure current (``touch`` redraws it, raising it)."""
        self.new()
        panes = spec.extra.get("panes")
        if spec.kind == "subplot" and panes:
            self.grid = spec
            self._select(panes[-1])
            if not touch:
                self._touched.discard(id(spec))
            return
        self._current = spec
        self._reuse = spec
        if touch:
            self.touch(spec)

    def close_spec(self, spec: FigureSpec) -> None:
        """``close(n)``: drop a figure, and tell the figure area."""
        self.forget(spec)
        self.closed.append(spec)

    def clear_current(self) -> None:
        """``clf``: empty the current figure, keeping its number and tab."""
        spec = self.figure()
        if spec is None or not self.has(spec):
            return
        spec.kind, spec.title, spec.xlabel, spec.ylabel = "xy", "", "", ""
        spec.traces, spec.extra = [], {}
        self.select_spec(spec)

    @staticmethod
    def _merge_extra(cur: FigureSpec, spec: FigureSpec) -> None:
        for key, value in spec.extra.items():
            if isinstance(value, list) and key != "colororder":
                cur.extra.setdefault(key, []).extend(value)
            else:
                cur.extra.setdefault(key, value)

    def ensure(self) -> FigureSpec:
        if self.current is None:
            self.collect(FigureSpec("xy", "", "", ""))
        return self.current

    def new(self) -> None:
        self._current = None
        self.hold = False
        self.grid = None
        self.pane = None
        self.colororder = None
        self.colormap = None
        self.pending = None
        self._reuse = None

    def subplot(self, rows: int, cols: int, cells: tuple[int, ...]) -> None:
        """Select (or add) the axes at ``cells`` of a rows × cols grid."""
        if self.grid is not None and "tiles" in self.grid.extra:
            self.new()                     # subplot after tiledlayout
        self._ensure_grid()
        self.grid.extra.pop("channels", None)
        for pane in self.grid.extra["panes"]:
            if (pane["rows"], pane["cols"], pane["cells"]) == (rows, cols,
                                                               cells):
                break
        else:
            pane = {"rows": rows, "cols": cols, "cells": cells,
                    "spec": None, "hold": False}
            self.grid.extra["panes"].append(pane)
        self._select(pane)

    def place(self, pane: dict) -> None:
        """
        Add a free-standing axes (``axes('Position', …)``) to the current
        figure and select it. A figure of one axes becomes a grid that
        holds it.
        """
        spec = self._current
        if self.grid is None and spec is not None and self.has(spec):
            inner = FigureSpec(spec.kind, spec.title, spec.xlabel,
                               spec.ylabel, spec.traces, spec.extra)
            hold = self.hold
            spec.kind, spec.title, spec.xlabel, spec.ylabel = \
                "subplot", "", "", ""
            spec.traces, spec.extra = [], {"panes": [
                {"rows": 1, "cols": 1, "cells": (1,), "spec": inner,
                 "hold": hold}]}
            self.grid, self.pane, self._reuse = spec, None, None
            self.touch(spec)
        self._ensure_grid()
        pane = {**pane, "spec": None, "hold": False}
        self.grid.extra["panes"].append(pane)
        self._select(pane)

    def _ensure_grid(self) -> None:
        if self.pane is not None:
            self.pane["hold"] = self.hold
        if self.grid is None:
            self._reuse = None
            self.grid = FigureSpec("subplot")
            self.grid.extra["panes"] = []
            self._add(self.grid)
            self._touched.add(id(self.grid))

    def _select(self, pane: dict) -> None:
        if self.pane is not None and self.pane is not pane:
            self.pane["hold"] = self.hold
        self.pane = pane
        self._current = pane["spec"]
        self.hold = pane["hold"]
        self.touch()

    # ── tiledlayout ─────────────────────────────────────────────

    def tiled(self, rows: int, cols: int, mode: str = "fixed") -> FigureSpec:
        """
        A new tiled layout: ``mode`` is ``"fixed"`` (rows × cols), or
        ``"flow"``, ``"horizontal"`` or ``"vertical"``, which grow as
        ``nexttile`` adds tiles.
        """
        order, cmap = self.colororder, self.colormap
        self.new()
        self.colororder, self.colormap = order, cmap
        self._ensure_grid()
        self.grid.extra["tiles"] = {"rows": rows, "cols": cols, "mode": mode}
        return self.grid

    def nexttile(self, tile: int | None = None,
                 span: tuple[int, int] = (1, 1)) -> dict:
        """Select tile ``tile`` (else the next free one), adding its axes."""
        if self.grid is None or "tiles" not in self.grid.extra:
            self.tiled(0, 0, "flow")
        layout = self.grid.extra["tiles"]
        panes = self.grid.extra["panes"]
        fixed = layout["mode"] == "fixed"
        rows, cols = layout["rows"], layout["cols"]
        taken = {c for p in panes for c in p["tiles"]}

        def covers(k: int) -> tuple[int, ...]:
            if not fixed:
                return (k,)
            r0, c0 = divmod(k - 1, cols)
            if c0 + span[1] > cols or r0 + span[0] > rows:
                raise MatlabError(f"Tile {k} with span [{span[0]} {span[1]}] "
                                  f"does not fit the {rows}-by-{cols} "
                                  f"layout.")
            return tuple((r0 + i) * cols + c0 + j + 1
                         for i in range(span[0]) for j in range(span[1]))

        def fits(k: int) -> bool:
            try:
                return not set(covers(k)) & taken
            except MatlabError:
                return False

        if tile is None:
            tile = 1
            while (fixed and tile <= rows * cols and not fits(tile)) or (
                    not fixed and tile in taken):
                tile += 1
            if fixed and tile > rows * cols:
                raise MatlabError("The tiled layout is full; ask "
                                  "tiledlayout for more tiles.")
        elif fixed and not 1 <= tile <= rows * cols:
            raise MatlabError(f"Tile {tile} is outside the {rows}-by-{cols} "
                              f"layout.")
        for pane in panes:
            if pane["tiles"][0] == tile:
                self._select(pane)
                return pane
        cells = covers(tile)
        pane = {"rows": rows, "cols": cols, "cells": cells, "tiles": cells,
                "spec": None, "hold": False}
        panes.append(pane)
        if not fixed:
            self._reflow()
        self._select(pane)
        return pane

    def _reflow(self) -> None:
        """Lay a growing layout's tiles out again on a grid that fits them."""
        layout = self.grid.extra["tiles"]
        panes = self.grid.extra["panes"]
        n = max(p["tiles"][0] for p in panes)
        if layout["mode"] == "horizontal":
            rows, cols = 1, n
        elif layout["mode"] == "vertical":
            rows, cols = n, 1
        else:
            cols = math.ceil(math.sqrt(n))
            rows = math.ceil(n / cols)
        for pane in panes:
            pane["rows"], pane["cols"] = rows, cols

    def select(self, handle: Graphic) -> None:
        """Make the axes a :class:`Graphic` names current again."""
        if handle.pane is not None:
            self.grid = handle.figure
            self._select(handle.pane)
        elif handle.kind == "axes" and handle.figure.kind == "subplot":
            self.grid = handle.figure            # it was alone when made
            self._select(handle.figure.extra["panes"][0])
        elif handle.kind == "axes":
            if self.pane is not None:
                self.pane["hold"] = self.hold
            self.grid, self.pane = None, None
            self._current = handle.figure

    def handle(self) -> Graphic | None:
        """A :class:`Graphic` for the current axes, made if need be."""
        spec = self.ensure()
        return Graphic("axes", self.grid if self.pane is not None else spec,
                       self.pane)

    def figure(self) -> FigureSpec | None:
        """The current figure: a subplot grid, or the current plot."""
        return self.grid if self.grid is not None else self._current

    def drawable(self) -> list[FigureSpec]:
        """The figures worth drawing: those with something on them."""
        def drawn(spec: FigureSpec | None) -> bool:
            return spec is not None and bool(
                spec.traces or spec.extra.get("texts")
                or spec.extra.get("annotations"))
        return [s for s in self.specs if drawn(s) or any(
            drawn(p["spec"]) for p in s.extra.get("panes", ()))]

    def to_draw(self) -> list[FigureSpec]:
        """
        What the sink should be sent at the end of a run: the figures it has
        not had yet, and those it has that this run touched — which it
        redraws in place. Resets the marks for the next run.
        """
        # A figure that is open but now empty (``clf``) is drawn again too.
        drawn = {id(s) for s in self.drawable()}
        out = [s for s in self.specs
               if (id(s) in self._shown and id(s) in self._touched)
               or (id(s) not in self._shown and id(s) in drawn)]
        self._shown.update(id(s) for s in out)
        self._touched.clear()
        return out

    def forget(self, spec: FigureSpec) -> None:
        """A figure closed in the window: plots after this start afresh."""
        self.specs[:] = [s for s in self.specs if s is not spec]
        self._shown.discard(id(spec))
        if spec is self.grid or spec is self._current:
            self.new()


class Graphic:
    """
    A handle to a tiled layout or an axes, from ``tiledlayout``,
    ``nexttile`` or ``gca``: passed first to ``title``, ``plot`` and the
    rest, it says which one they act on.
    """

    def __init__(self, kind: str, figure: FigureSpec,
                 pane: dict | None = None) -> None:
        self.kind = kind                   # "layout" or "axes"
        self.figure = figure
        self.pane = pane

    @property
    def spec(self) -> FigureSpec | None:
        """The axes' own figure spec (None for an axes not yet drawn in)."""
        if self.kind == "layout":
            return self.figure
        if self.pane is None and self.figure.kind == "subplot":
            panes = self.figure.extra["panes"]
            return panes[0]["spec"] if panes else None
        return self.pane["spec"] if self.pane is not None else self.figure

    _ml_graphic = True
    ml_vec = True                          # joins with other handles

    @property
    def ml_class(self) -> str:
        return "matlab.graphics.layout.TiledChartLayout" \
            if self.kind == "layout" else "matlab.graphics.axis.Axes"

    def ml_shape(self) -> tuple[int, int]:
        return (1, 1)

    def __call__(self, *args, **_):
        """``ax(1)``: the axes itself."""
        found = lib_handles.Handles.of([self])(*args)
        return found

    def _ml_field(self, rt, name: str):
        return lib_handles.item_get(rt, self, name)

    def _ml_assign(self, rt, kind, key, rest, value, owned=False):
        return lib_handles.graphic_assign(self, rt, kind, key, rest, value)

    def ml_isequal(self, lib, *others) -> bool:
        return lib_handles.Handles.of([self]).ml_isequal(lib, *others)

    def __repr__(self) -> str:
        return "  TiledChartLayout" if self.kind == "layout" else "  Axes"


# ──────────────────────────────────────────────────────────────
#  The runtime
# ──────────────────────────────────────────────────────────────

#: The types two operands must have for :data:`_ON_NUMBERS`. Exactly these:
#: a bool, a typed integer and a handle are subclasses with rules of their own.
_PLAIN = frozenset((int, float))

#: What each operator does to two plain numbers, the same as its method.
_ON_NUMBERS = {
    "plus": lambda a, b: _nt.whole(a + b),
    "minus": lambda a, b: _nt.whole(a - b),
    "times": lambda a, b: _nt.whole(a * b),
    "mtimes": lambda a, b: _nt.whole(a * b),
    "rdivide": lambda a, b: _divide(a, b),
    "mrdivide": lambda a, b: _divide(a, b),
    "power": lambda a, b: _real_if_zero_imag(_power(a, b)),
    "mpower": lambda a, b: _real_if_zero_imag(_power(a, b)),
    "eq": operator_eq, "ne": operator_ne, "lt": operator_lt,
    "le": operator_le, "gt": operator_gt, "ge": operator_ge,
}


def _symbolic_aware(name: str):
    """
    Route an operator to :func:`.symbolic.binary` when either side is
    symbolic. Two plain numbers, which is most of what a loop does, go
    straight to Python: every test below asks about something they are not.
    """
    fast = _ON_NUMBERS.get(name)

    def wrap(method):
        @functools.wraps(method)
        def operator(self, a, b):
            if fast is not None and type(a) in _PLAIN and type(b) in _PLAIN:
                return fast(a, b)
            if _is_sym(a) or _is_sym(b):
                return _symbolic.binary(name, a, b)
            if isinstance(a, _cls.ClassObject) \
                    or isinstance(b, _cls.ClassObject):
                return _cls.overload_binary(name, a, b)
            return method(self, a, b)
        return operator
    return wrap


def _exact_int64_power(name: str, a, b, cls: str):
    """
    ``a .^ b`` of 64-bit integers, in integer
    arithmetic: a double cannot hold the low bits of a value above 2^53.
    ``None`` when an operand is not whole (a fractional double), then the
    double route and its rounding apply.
    """
    A, B = np.asarray(a), np.asarray(b)
    if name == "mpower" and (A.size != 1 or B.size != 1):
        return None
    for x in (A, B):
        if x.dtype.kind == "c" or x.dtype.kind == "f" and not np.all(
                np.isfinite(x) & (x == np.round(x))):
            return None
    if np.any(B < 0):
        return None
    if A.size and B.size:
        base, power = _nt._largest(A), _nt._largest(B)
        if base <= 1 or power * math.log2(base) < 52:
            return None                             # a double does it as well
    lo, hi = _nt.intlimits(cls)
    ao = np.vectorize(int, otypes=[object])(A) if A.size else A.astype(object)
    bo = np.vectorize(int, otypes=[object])(B) if B.size else B.astype(object)
    with np.errstate(all="ignore"):
        wide = ao ** bo
    if np.any(
            np.vectorize(lambda v: abs(v) > 1 << 200, otypes=[bool])(wide)):
        return None
    clipped = np.vectorize(lambda v: min(max(v, lo), hi),
                           otypes=[object])(wide)
    out = np.array(clipped.tolist(), dtype=_nt.INTS[cls]).reshape(
        np.shape(clipped))
    return out[()] if out.ndim == 0 else out


#: The operators on two matrices that are element by element for a scalar:
#: which operand must be one (0, 1, or either).
_SCALAR_FORM = {"mtimes": ("times", (0, 1)), "mrdivide": ("rdivide", (1,)),
                "mldivide": ("ldivide", (0,))}


def _exact_operator(name: str, a, b, cls: str):
    """``a op b`` of 64-bit integers that a double cannot hold, else ``None``."""
    if name in _SCALAR_FORM:
        name, which = _SCALAR_FORM[name]
        if all(np.size((a, b)[k]) != 1 for k in which):
            return None
    if name not in ("plus", "minus", "times", "rdivide", "ldivide"):
        return None
    try:
        return _nt.exact_binary(name, a, b, cls)
    except ValueError:              # sizes that do not match: said below
        return None


_NARROWS_COMPLEX = frozenset(("sum", "prod", "cumsum", "cumprod", "mean",
                              "dot", "trace", "det", "conv", "polyval",
                              "max", "min", "median", "cummax", "cummin",
                              "fft", "fft2", "fftn", "sort", "cumtrapz",
                              "trapz"))


def _real_if_zero_imag(x):
    """A computed complex value whose imaginary parts are all zero is real
    (MathWorks, ``complex``); one made by ``complex(a, 0)`` stays complex
    until arithmetic touches it."""
    if type(x) is tuple:
        return tuple(_real_if_zero_imag(v) for v in x)
    if type(x) in (complex, np.complex128):
        return float(x.real) if x.imag == 0 else x
    if type(x) is np.ndarray and x.dtype == np.complex128 \
            and not np.any(x.imag):
        return np.ascontiguousarray(x.real)
    return x


def _lti_options(fn: str):
    """``tf/zpk/ss(..., 'InputName', 'u', 'Variable', 'p')``: the names and
    the variable the model is built with."""
    def decorate(method):
        @functools.wraps(method)
        def wrapper(self, *args):
            sys = method(self, *args)
            if not _is_lti(sys):
                return sys
            first = next((i for i, a in enumerate(args)
                          if isinstance(a, str)), None)
            if first is None:
                return sys
            opts = args[first:]
            for name, value in zip(opts[::2], opts[1::2], strict=False):
                key = _LTI_SHORT.get(str(name), str(name)).lower()
                if key in ("inputname", "outputname", "statename"):
                    if key == "statename" and not isinstance(
                            sys, ctl.StateSpace):
                        continue
                    sys = _lti_set(sys, key, value)
                elif key == "variable" and isinstance(
                        sys, ctl.TransferFunction):
                    sys = copy.deepcopy(sys)
                    sys._evans_variable = str(value)
            return sys
        return wrapper
    return decorate


def _promote_models(a, b):
    """Models of different kinds combine as the higher one, ss over tf
    (MathWorks, "Model Interconnection": ss outranks tf), whatever the
    order of the operands."""
    if _is_lti(a) != _is_lti(b):
        # A complex gain would be cut to its real part, or worse.
        from .api import _real
        if _is_lti(a):
            b = _real(b, "model arithmetic")
        else:
            a = _real(a, "model arithmetic")
    if _is_lti(a) and _is_lti(b):
        from .api import _rank_up
        return _rank_up(a, b)
    return a, b


def _typed_binary(method):
    """
    Integer and single operands (see :mod:`.numtypes`) and string operands:
    work in double and cast the answer, or treat the text as text.
    """
    @functools.wraps(method)
    def operator(self, a, b):
        if isinstance(a, (Str, StrArray)) or isinstance(b, (Str, StrArray)):
            return self._string_operator(method.__name__, a, b)
        # Arithmetic on a char is on its character codes: 'a' + 1 is 98.
        a, b = (_char_operand(_one_operand(x)) for x in (a, b))
        if _nt.is_typed(a) or _nt.is_typed(b):
            cls = _nt.check_pair(a, b)
            exact = _exact_operator(method.__name__, a, b, cls)
            if exact is not None:
                return exact
            if cls in ("int64", "uint64") and method.__name__ in ("power", "mpower"):
                exact = _exact_int64_power(method.__name__, a, b, cls)
                if exact is not None:
                    return exact
            out = method(self, _nt.to_double(a), _nt.to_double(b))
            if isinstance(out, (np.ndarray, np.generic, int, float,
                                complex)) and not isinstance(out, bool):
                return _nt.cast(out, cls)
            return out
        # numpy makes int64 of bool * int; MATLAB's answer is a double.
        # A logical array is numbers too: [true true] + [true true] is 2 2.
        a, b = _bool_to_double(a), _bool_to_double(b)
        a, b = _promote_models(a, b)
        return _real_if_zero_imag(_nt.plain(method(self, a, b)))
    return operator


def _read_mlx_code(path: str) -> str:
    """The code of a live script or live function, as one ``.m`` text."""
    from .live.mlx import MlxError, read_mlx
    try:
        document = read_mlx(path)
    except (MlxError, OSError) as exc:
        raise MatlabError(f"{os.path.basename(path)}: {exc}") from None
    return "\n".join(c.source for c in document.code_cells()) + "\n"


class Runtime:
    """Bound to one console namespace as ``__ml__``."""

    COLON = COLON
    End = staticmethod(End)
    MException = MException
    ScriptReturn = ScriptReturn
    too_many_inputs = staticmethod(too_many_inputs)

    def __init__(self, namespace: dict, base: dict | None = None,
                 clear: Callable[..., None] | None = None) -> None:
        self.ns = namespace
        self.base = base or {}
        self._clear = clear
        self.figures = Figures()
        self.script_functions: set[str] = set()
        #: Compiled name of a function file's chunk -> (file name, MATLAB
        #: line of each Python line, the file's lines): for error reports.
        self.frames: dict[str, tuple[str, list[int], list[str]]] = {}
        #: The same for the script being run: its chunks' line maps, its text.
        self.running: tuple[dict, list[str]] = ({}, [])
        #: The file each of those frames was compiled from (``mfilename``).
        self.frame_paths: dict[str, str] = {}
        #: The script open in the editor and running (None at the prompt).
        self.script_file: str | None = None
        #: ``lastwarn``: the last warning's message and identifier.
        self.last_warning: tuple[str, str] = ("", "")
        self._tic = time.perf_counter()
        #: The running script's folder; ``cd`` moves away from it.
        self.script_folder: str | None = None
        self._cwd: str | None = None
        #: Folders added with ``addpath``, searched after the current one.
        self.path: list[str] = []
        #: The open project's folder (set by the window): ``open_system`` and
        #: ``load_system`` also look in its ``models`` folder.
        self.project_root: str | None = None
        #: Only the library's own functions: no ``name.m`` or ``+package`` is
        #: looked for in any folder. For expressions of a file that is not
        #: trusted, where a ``sqrt.m`` beside it must not stand for ``sqrt``.
        self.builtin_only = False
        self._listing: dict[str, set[str]] = {}
        self._files: dict[str, tuple[int, Callable, list]] = {}
        #: The interpreter's :class:`~.tracer.Tracer`, so that a function
        #: file's lines can be stopped in and paused on as a script's are.
        self.tracer = None
        #: Set once "no audio output" has been said, so it is said once.
        self._quiet = False
        #: ``global`` variables, shared by every function that declares
        #: them; those declared at the prompt are mirrored in the workspace.
        self.global_vars: dict[str, Any] = {}
        self._workspace_globals: set[str] = set()
        self._depth = 0                  # nested calls of MATLAB functions
        if sys.getrecursionlimit() < _PYTHON_RECURSION:
            sys.setrecursionlimit(_PYTHON_RECURSION)
        #: The :class:`~.interpreter.Interpreter` this runtime serves, if any.
        self.host = None
        #: Simulink models loaded with ``load_system`` and friends, by name.
        self.models: dict[str, Any] = {}
        #: ``classdef`` support: the classes whose methods are running (for
        #: access checks), the accessors being run, and every method name a
        #: loaded class defines (see :class:`.classes.Dispatcher`).
        self.class_ctx: list = []
        self.class_busy: set = set()
        self.method_index: set[str] = set()
        self.lib = _Library(self)

    # ── names ───────────────────────────────────────────────────

    def own(self, name: str, glob: dict, loc: dict):
        """
        A variable of this scope that shares a function's name, or the
        function while it is not assigned yet. A function's scope does not
        see a workspace variable of the same name.
        """
        if loc is not glob and _ns_key(name) not in loc:
            glob = loc = self.base
        return self.lookup(name, glob, loc)

    def function_handle(self, name: str, glob: dict, loc: dict):
        """``@name`` for a name the library also has: a function of the
        script, then a file, then the library; never a variable."""
        if "." in name:                       # @package.f, @Class.method
            first, *rest = name.split(".")
            value = self.class_ref(first, glob, loc)
            for part in rest:
                value = self.field(value, part, False)
            return value
        key = _ns_key(name)
        for scope in (loc, glob):
            value = scope.get(key)
            if _is_function(value) and user_name(key) in self.script_functions:
                return value
        path = self.find_file(name)
        if path is not None:
            return self._file_function(name, path)
        if name in self.lib.names:
            return getattr(self.lib, _lib_attr(name))
        return self.lookup(name, glob, loc)

    def lookup(self, name: str, glob: dict, loc: dict, dispatch: bool = True,
               call: bool = False, cap: dict | None = None):
        """
        Resolve a name the script never assigns.

        A variable from the console wins; then a function file ``name.m``
        in the current folder or on the path, as in MATLAB; then the MATLAB
        library (whose ``zeros(3)`` is 3×3, unlike numpy's); then the
        console's commands.
        """
        key = _ns_key(name)
        if cap is not None:
            # Inside an anonymous function: what it captured, then functions;
            # variables made since are not visible.
            if name in cap:
                return cap[name]
            glob = loc = {k: v for k, v in glob.items()
                           if v is self.base.get(k, object())
                           or (_is_function(v) and user_name(k) in
                               self.script_functions)}
        if loc is not glob and key in loc and not (
                call and name in ("nargin", "nargout")
                and type(loc[key]) is int):
            # (inside a function ``nargin`` is the call's count, but
            # ``nargin('f')`` still asks about a function)
            return loc[key]
        if loc is not glob and name in loc.get("_loaded", ()):
            return loc["_loaded"][name]         # ``load`` in this function
        if dispatch and name in self.method_index:
            held = glob.get(key, glob)
            if held is glob or held is self.base.get(key, object()):
                return _cls.Dispatcher(self, name, glob, loc)
        if key in glob:
            value = glob[key]
            if not (name in self.lib.names
                    and value is self.base.get(key, object())):
                return value
        path = self.find_file(name)
        if path is not None:
            return self._file_function(name, path)
        if name in self.lib.names:
            return getattr(self.lib, _lib_attr(name))
        # The folder may have gained the file since it was last listed.
        path = self.find_file(name, refresh=True)
        if path is not None:
            return self._file_function(name, path)
        folders = [] if self.builtin_only else self.package_folders(
            name, [self.folder, *self.path])
        if folders:
            return Package(name, folders)
        from .matlab_names import missing_message
        raise MatlabError(missing_message(name))

    @staticmethod
    def package_folders(name: str, parents: list[str]) -> list[str]:
        """The folders ``+name`` in ``parents``."""
        found = (os.path.join(p, "+" + name) for p in parents)
        return [f for f in found if os.path.isdir(f)]

    def load_values(self, args: tuple) -> dict:
        """What ``load`` in a function reads, by variable name."""
        return dict(self.call(self.lib.f_load, args, nargout=-1))

    def evaluate(self, text: str):
        """
        The value of one MATLAB expression in the base workspace.

        Nothing is assigned and nothing is printed: this is how a Simulink
        block's ``Kp`` or ``2*pi*f`` is read. The text is parenthesised
        before translation, so it must be one expression; ``a = 1`` or two
        statements are a syntax error rather than a side effect.
        """
        import contextlib
        import io

        from .matlab import MatlabSyntaxError, translate
        text = str(text).strip()
        if not text:
            raise MatlabError("the expression is empty.")
        try:
            chunks = translate(f"__evans_value__ = ({text});")
        except MatlabSyntaxError as exc:
            raise MatlabError(
                f"not a MATLAB expression ({exc.message}).") from None
        self.ns.setdefault("__ml__", self)
        scope: dict[str, Any] = {}
        sink = io.StringIO()
        with contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
            for chunk in chunks:
                exec(compile(chunk.python, "<expression>", "exec"),
                     self.ns, scope)
        return scope["__evans_value__"]

    # ── global and persistent ───────────────────────────────────

    def declare_global(self, name: str, workspace: bool):
        """``global x``: the shared value, ``[]`` until something sets it."""
        if workspace:
            self._workspace_globals.add(name)
        return self.global_vars.setdefault(name, np.zeros((0, 0)))

    def sync_workspace_globals(self) -> None:
        """The workspace's copy of a global is what the prompt last
        assigned: the shared value follows it."""
        for name in self._workspace_globals:
            if name in self.ns and name in self.global_vars \
                    and self.ns[name] is not self.global_vars[name]:
                self.global_vars[name] = self.ns[name]

    def get_global(self, name: str):
        return self.global_vars.get(name, np.zeros((0, 0)))

    def set_global(self, name: str, value) -> None:
        self.global_vars[name] = value
        if name in self._workspace_globals:
            self.ns[name] = value

    @staticmethod
    def persistent(store: dict, name: str):
        """``persistent x``: ``[]`` on a function's first call, then kept."""
        return store.setdefault(name, np.zeros((0, 0)))

    def existing(self, name: str, scope: dict):
        """
        The current value of a variable about to be indexed into.

        The console's presets — ``s``, ``pi``, the commands — are not
        variables the script made: ``s.name = 'x'`` builds a new struct, as
        it would in a fresh MATLAB workspace.
        """
        value = scope.get(name)
        if value is not None and value is self.base.get(name, object()):
            return None
        return value

    # ── the current folder and the path ─────────────────────────

    @property
    def folder(self) -> str:
        """MATLAB's current folder: ``cd``'s, else the script's, else the
        open project's, else ours."""
        return (self._cwd or self.script_folder or self.project_root
                or os.getcwd())

    def resolve(self, name) -> str:
        """A file name as a script wrote it, made absolute."""
        if not isinstance(name, (str, CharMatrix, os.PathLike)):
            raise MatlabError("A file name must be a character vector or "
                              "string scalar.")
        name = _as_text(name)
        if os.sep == "/":
            name = name.replace("\\", "/")     # "data\x.wav" written on Windows
        name = os.path.expanduser(name)
        return os.path.normpath(name if os.path.isabs(name)
                                else os.path.join(self.folder, name))

    def locate(self, name, ending: str = "") -> str:
        """
        A file to read, made absolute: from the current folder, else from the
        folders on the path, ``Data/x.mat`` within one of them included. With
        ``ending`` the name may leave it out.
        """
        full = self.resolve(name)
        text = _as_text(name)
        if os.sep == "/":
            text = text.replace("\\", "/")
        for folder in [self.folder, *self.path]:
            for tail in ("", ending) if ending else ("",):
                found = os.path.normpath(os.path.join(folder, text + tail))
                if os.path.isfile(found):
                    return found
        return full

    def cd(self, folder) -> None:
        target = self.resolve(folder)
        if not os.path.isdir(target):
            raise MatlabError(f"Cannot CD to {_as_text(folder)} (Name is "
                              f"nonexistent or not a folder).")
        self._cwd = target

    def find_file(self, name: str, refresh: bool = False) -> str | None:
        """
        ``name.m`` (or the live ``name.mlx``) in the current folder, then
        on the path.

        Folders are listed once per run (and again on a miss), so a loop
        calling ``zeros`` does not touch the disk every time round.
        """
        if self.builtin_only:
            return None
        for folder in [self.folder, *self.path]:
            names = None if refresh else self._listing.get(folder)
            if names is None:
                try:
                    names = {e.name for e in os.scandir(folder)
                             if e.name.endswith((".m", ".mlx"))
                             and e.is_file()}
                except OSError:
                    names = set()
                self._listing[folder] = names
            for ending in (".m", ".mlx"):
                if name + ending in names:
                    return os.path.join(folder, name + ending)
        return None

    def _file_function(self, name: str, path: str):
        """
        Load a function file as a callable, cached until the file changes.

        A file that starts with ``function`` defines its first function
        under the file's name, with the rest as its local functions; they
        run in a namespace of their own, so they see none of the caller's
        variables. Any other file is a script, run in the workspace.
        """
        try:
            stamp = os.stat(path).st_mtime_ns
        except OSError:
            raise MatlabError(f"Unrecognized function or variable "
                              f"'{name}'.") from None
        cached = self._files.get(path)
        if cached is not None and cached[0] == stamp:
            self._watch_file(cached[2], path)
            return cached[1]
        from .matlab import MatlabSyntaxError, translate
        live = path.endswith(".mlx")
        try:
            source = _read_mlx_code(path) if live else read_m(path)
        except UnicodeDecodeError:
            raise MatlabError(f"{name}.m is not a text file.") from None
        try:
            chunks = translate(source, allow_classdef=True)
        except MatlabSyntaxError as exc:
            raise MatlabError(f"{os.path.basename(path)}, line {exc.line}: "
                              f"{exc.message}") from None
        functions = [c for c in chunks if c.function]
        watched = []
        if "__ml_class__" in "".join(c.python for c in chunks):
            scope = dict(self.base)
            scope["__ml__"] = self
            for chunk in chunks:
                code = compile(chunk.python, self._frame_file(
                    name, chunk, source, path), "exec")
                watched.append((code, chunk.lines, True))
                exec(code, scope)
            fn = scope["__ml_class__"].constructor()
        elif functions and min(c.first for c in functions) == min(
                c.first for c in chunks):
            scope = dict(self.base)
            scope["__ml__"] = self
            for chunk in functions:
                code = compile(chunk.python, self._frame_file(
                    name, chunk, source, path), "exec")
                watched.append((code, chunk.lines, True))
                exec(code, scope)
            main = min(functions, key=lambda c: c.first)
            fn = scope[re.search(r"^def (\w+)\(", main.python, re.M).group(1)]
        else:
            codes = [compile(c.python, self._frame_file(name, c, source, path),
                             "exec") for c in chunks]
            watched = [(code, c.lines, c.function)
                       for code, c in zip(codes, chunks, strict=False)]

            def fn(*_args, nargout=0):
                for code in codes:
                    exec(code, self.ns)

            fn._ml_function = fn._ml_nargout = True
            fn.__name__ = name
        self._files[path] = (stamp, fn, watched)
        self._watch_file(watched, path)
        return fn

    def _frame_file(self, name: str, chunk, source: str,
                    path: str | None = None) -> str:
        """
        The name a file's chunk is compiled under, and the record that lets
        an error in it say which file, which line, and what that line says.
        """
        filename = f"<{name}.m:{chunk.first}>"
        self.frames[filename] = (name, chunk.lines, source.splitlines())
        if path:
            self.frame_paths[filename] = path
        return filename

    def _watch_file(self, watched: list, path: str) -> None:
        """
        Hand a function file's code to the tracer, under the file's own
        line numbers. Again at every call: a run's end forgets code the
        workspace does not hold, and this cache is not the workspace.
        """
        if self.tracer is None:
            return
        from .tracer import file_key
        key = file_key(path)
        for code, lines, quiet in watched:
            self.tracer.watch(code, lines, debuggable=True, quiet=quiet,
                              file=key)

    def read(self, name: str, glob: dict, loc: dict, cap: dict | None = None):
        """
        A bare name in an expression. A variable is its value, even a
        function handle (``cellfun(f, c)``); a command or function file is
        called with no inputs.
        """
        if cap is not None and name in cap:
            return cap[name]
        value = self.lookup(name, glob, loc, cap=cap)
        if _is_function(value):
            key = _ns_key(name)
            held = loc[key] if loc is not glob and key in loc \
                else glob.get(key)
            if held is value and value is not self.base.get(key, object()) \
                    and not (name in self.script_functions
                             and getattr(value, "__name__", "") == key):
                return value
        return self.value(value)

    def class_ref(self, name: str, glob: dict, loc: dict):
        """``Name`` before a ``.``: a class if it is one, else as ever."""
        cls = getattr(self.lookup(name, glob, loc), "_ml_class", None)
        return cls if cls is not None else self.read(name, glob, loc)

    def class_named(self, name: str):
        """The :class:`.classes.ClassDef` of a class file on the path."""
        path = self.find_file(name)
        cls = None
        if path is not None:
            cls = getattr(self._file_function(name, path), "_ml_class", None)
        if cls is None:
            raise MatlabError(f"Undefined class '{name}'.")
        return cls

    def make_class(self, name, supers, attrs, props, methods, enums, events):
        return _cls.build(self, name, supers, attrs, props, methods, enums,
                          events)

    def super_call(self, klass, superclass, method, args, nargout=1,
                   obj=None):
        return _cls.super_call(self, klass, superclass, method, args,
                               nargout, obj)

    def containers_map(self, glob: dict, loc: dict, args: tuple,
                       bare: bool = False):
        """
        ``containers.Map(...)``, the class — unless ``containers`` is a
        variable of the user's, which wins as any variable does.
        """
        held = loc["containers"] if loc is not glob and "containers" in loc             else glob.get("containers")
        if held is not None:
            member = self.field(held, "Map")
            return member if bare or not args else self.index(member, args)
        return self.lib.f_containers_Map(*args)

    def value(self, x):
        """A bare function name in an expression calls it with no inputs."""
        if _is_function(x):
            return self.call(x, (), nargout=1)
        return x

    def function(self, fn):
        """Decorator for a script's local functions."""
        fn._ml_function = True
        fn._ml_nargout = True
        self.script_functions.add(fn.__name__)
        return fn

    def function_with(self, outputs: tuple, inputs: int | None = None):
        """The decorator for a translated function that remembers its
        declared outputs (``nargout('f')`` reads them), and its inputs'
        count where the Python signature does not say it."""
        def decorate(fn):
            fn._ml_outputs = tuple(outputs)
            if inputs is not None:
                fn._ml_inputs = inputs
            return self.function(fn)
        return decorate

    @staticmethod
    def anon(fn, text: str):
        """An anonymous function, remembering how it was written."""
        fn._ml_text = text
        return fn

    @staticmethod
    def _assigned(values: tuple, nargout: int, names: tuple, name: str):
        """MATLAB stops when an output the caller asked for was never
        set; with no output asked for, an unset first one is fine."""
        for k in range(min(nargout, len(values), len(names))):
            if values[k] is None:
                raise MatlabError(
                    f'Output argument "{names[k]}" (and possibly others) '
                    f'not assigned a value in the execution with '
                    f'"{name}" function.')

    @staticmethod
    def outputs(values: tuple, nargout: int, names: tuple = (),
                name: str = ""):
        Runtime._assigned(values, nargout, names, name)
        if nargout <= 1:
            return values[0] if values else None
        return values[:nargout]

    @staticmethod
    def outputs_var(named: tuple, varargout, nargout: int, name: str,
                    names: tuple = ()):
        """Outputs of a function whose last output is ``varargout``."""
        rest = list(varargout) if isinstance(varargout, Cell) else (
            [] if varargout is None else [varargout])
        values = named + tuple(rest)
        Runtime._assigned(named, nargout, names, name)
        if len(values) < nargout:
            missing = nargout - len(named)
            raise MatlabError(
                f'Output argument "varargout{{{missing}}}" (and possibly '
                f'others) not assigned a value in the execution with '
                f'"{name}" function.')
        if nargout <= 1:
            return values[0] if values else None
        return values[:nargout]

    # ── arguments blocks ────────────────────────────────────────

    @staticmethod
    def new_symbol(name: str, dims, flags):
        """The symbol (or matrix of them) that ``syms name`` makes."""
        return _symbolic.new_symbol(name, dims, flags)

    @staticmethod
    def bind_arguments(given: tuple, plain: int, needed: int, rest: list,
                       named: dict) -> tuple:
        """
        A call's inputs, shared out the way an ``arguments`` block says:
        ``plain`` positional ones (the first ``needed`` required), then the
        repeating ones, then ``Name, value`` pairs. The last item returned
        is ``nargin``, which counts the positional ones only.
        """
        known = {k.lower(): (owner, k) for owner, keys in named.items()
                 for k in keys if k != "?"}
        open_ended = next((o for o, keys in named.items() if "?" in keys),
                          None)

        def is_name(v) -> bool:
            return isinstance(v, str) and (v.lower() in known or (
                open_ended is not None and v.isidentifier()))

        n = 0
        while n < len(given) and (n < plain or rest):
            if n >= needed and named and is_name(given[n]) \
                    and (len(given) - n) % 2 == 0:
                break
            n += 1
        head, pairs = list(given[:n]), given[n:]
        if n < needed:
            raise MatlabError("Invalid argument list. Function requires "
                              f"{needed - n} more input(s).",
                              "MATLAB:minrhs")
        if pairs and not named:
            raise too_many_inputs()
        if pairs and not is_name(pairs[0]) and not isinstance(pairs[0], str):
            raise too_many_inputs()
        if len(pairs) % 2:
            raise MatlabError("Name-value arguments must come in pairs.")
        groups = {owner: Struct() for owner in named}
        found: dict = {}
        for name, value in zip(pairs[::2], pairs[1::2], strict=True):
            if not isinstance(name, str):
                raise MatlabError("Name-value arguments must come in pairs.")
            hit = known.get(name.lower())
            if hit is None and open_ended is not None:
                hit = (open_ended, str(name))
            if hit is None:
                raise MatlabError(f"'{name}' is not a recognized name of a "
                                  f"name-value argument.")
            found[hit] = share(value)
        for owner, keys in named.items():       # in the order declared
            for key in keys:
                if (owner, key) in found:
                    groups[owner][key] = found.pop((owner, key))
        for (owner, key), value in found.items():
            groups[owner][key] = value
        out = head[:plain] + [None] * (plain - len(head))
        if rest:
            extra = head[plain:]
            if len(extra) % len(rest):
                raise MatlabError("Repeating arguments must come in groups "
                                  f"of {len(rest)}.")
            out += [Runtime.varargs(tuple(extra[k::len(rest)]))
                    for k in range(len(rest))]
        return (*out, *groups.values(), n)

    @staticmethod
    def _invalid(where: str, text: str) -> MatlabError:
        return MatlabError(f"Invalid {where}. {text}",
                           "MATLAB:validation:UnableToConvert")

    def convert_argument(self, value, dims, cls: str, where: str):
        """An input made the class and the size its declaration gives."""
        if cls:
            try:
                value = self._to_class(value, cls)
            except MatlabError as exc:
                raise self._invalid(where, str(exc)) from None
            if value is _MISSING:
                raise self._invalid(where, f"Value must be of type {cls} or "
                                    "be convertible to it.")
        if dims is None:
            return value
        have = _dims_of(value) if not isinstance(value, str) or isinstance(
            value, Str) else (1, len(value)) if value else (0, 0)
        if isinstance(value, Str):
            have = (1, 1)

        def fits(size) -> bool:
            size = tuple(size) + (1,) * (len(dims) - len(size))
            return len(size) == len(dims) and all(
                d is None or d == n for d, n in zip(dims, size, strict=True))

        if fits(have):
            return value
        if len(have) == 2 and len(dims) == 2 and 1 in dims \
                and 1 in have and fits(have[::-1]):
            return self.transpose(value)      # a column given for a row
        if have == (1, 1) and isinstance(value, (int, float, complex,
                                                 np.generic)):
            shape = tuple(1 if d is None else d for d in dims)
            return self.lib.f_repmat(value, *shape)
        if dims == [1, 1] or tuple(dims) == (1, 1):
            raise self._invalid(where, "Value must be a scalar.")
        if len(dims) == 2 and 1 in dims and None in dims:
            raise self._invalid(where, "Value must be a vector.")
        text = "-by-".join(":" if d is None else str(d) for d in dims)
        raise self._invalid(where, f"Value must be of size {text}.")

    def _to_class(self, value, cls: str):
        """``value`` as class ``cls``; _MISSING when it cannot be."""
        lib = self.lib
        if lib.f_isa(value, cls):
            return value
        if cls in ("double", "single", "logical", "string", *_nt.INT_NAMES):
            if isinstance(value, (Mapping, StructArray)) or _is_function(
                    value) or (isinstance(value, Cell) and cls != "string"
                               and not isinstance(value, StrArray)):
                return _MISSING
            if cls != "string" and isinstance(value, str):
                if isinstance(value, Str):
                    return lib.f_str2double(str(value)) \
                        if cls == "double" else _MISSING
                value = _as_array([float(ord(c)) for c in value])
            return self.call(getattr(lib, f"f_{cls}"), (value,))
        if cls == "char":
            return str(value) if isinstance(value, str) else _MISSING
        if cls == "function_handle":
            return value if callable(value) and _is_function(value) \
                else _MISSING
        if cls in ("cell", "struct", "numeric", "table", "sym", "tf", "ss",
                   "zpk"):
            if cls == "sym" and _is_number(value):
                return _symbolic.to_sym(value)
            if cls == "zpk" and _is_lti(value):
                return value
            return _MISSING
        if isinstance(value, _cls.ClassObject):
            return _MISSING
        return value                # a class Evans does not have

    def validate_argument(self, check: Callable, where: str) -> None:
        """Run one validator, naming the argument when it objects."""
        try:
            check()
        except MatlabError as exc:
            raise self._invalid(where, str(exc)) from None

    # ── calls and indexing ──────────────────────────────────────

    def call(self, f, args: tuple, nargout: int = 1, names=None,
             nested: bool = False):
        if _is_function(f) or (callable(f) and not _is_lti(f)
                               and not isinstance(f, (np.ndarray, str,
                                                      Mapping, list))):
            if nested and not getattr(f, "ml_class", None) and any(
                    isinstance(a, Deferred) for a in args):
                # A function called inside an index with ``end`` in its
                # arguments: wait until the index knows its length.
                return _defer(
                    lambda *vals: self.call(f, vals, nargout, names), *args)
            if any(isinstance(a, Deferred) for a in args) and not getattr(
                    f, "ml_class", None):
                raise MatlabError("'end' can only be used inside an index.")
            args = tuple(None if a is COLON else a for a in args)
            if self.method_index and args:
                # The callee was looked up before a class in the arguments
                # was loaded: dispatch on the object now.
                name = getattr(f, "__name__", "")
                name = name[2:] if name.startswith("f_") else name
                if name in self.method_index and not isinstance(
                        f, (_cls.Dispatcher, _cls.BoundMethod))                         and any(isinstance(a, _cls.ClassObject)
                                for a in args):
                    return _cls.Dispatcher(self, name, self.ns, self.ns)(
                        *args, nargout=nargout)
            kwargs = {}
            if nargout >= 1 and getattr(f, "_ml_outputs", None) == () \
                    and getattr(f, "_ml_function", False):
                raise MatlabError("Too many output arguments.",
                                  "MATLAB:maxlhs")
            if getattr(f, "_ml_nargout", False):
                kwargs["nargout"] = nargout
            elif getattr(f, "_ml_text", None) is not None and nargout != 1:
                kwargs["_nargout"] = nargout     # an anonymous function's
            if names is not None and getattr(f, "_ml_names", False):
                kwargs["names"] = names
            name = None
            if getattr(f, "__self__", None) is self.lib:
                name = self.lib.func_names.get(id(f.__func__))
            library = name is not None
            if library:
                if name not in _KEEPS_NOTHING:
                    disown_all()            # it may keep what it is given
            elif not (getattr(f, "_ml_function", False)
                      or getattr(f, "_ml_text", None) is not None):
                # Not MATLAB code (which shares its parameters itself):
                # Python may keep its arguments or read the workspace.
                disown_all()
            if library and (name in _DATA_ARGS or name in _DATA_NO_TEXT):
                args = _data_args(self.lib, name, args)
            if library and name in _CHAR_AS_NUMBERS and any(
                    isinstance(a, CharMatrix) for a in args):
                args = tuple(a.codes() if isinstance(a, CharMatrix) else a
                             for a in args)
            if library and name in ("series", "parallel", "feedback") \
                    and len(args) >= 2:
                first = _promote_models(args[0], args[1])
                args = first + tuple(args[2:])
            if library and name in _nt.LOGICAL_DOUBLE:
                args = tuple(float(a) if isinstance(a, (bool, np.bool_))
                             else _bool_to_double(a) for a in args)
            typed_args = args
            if library:
                if name in _nt.COMPUTE and any(_nt.is_typed(a) for a in args):
                    if name in ("mod", "rem") and len(args) == 2:
                        done = _nt.exact_binary(
                            name, *args, _nt.check_pair(*args, name))
                        if done is not None:
                            return _normalise(done) if np.ndim(done) else done
                    if name in ("floor", "ceil", "round", "fix") \
                            and len(args) == 1 and _nt.is_int(args[0]):
                        return args[0]
                    args = _nt.exact_function(name, args)
            if getattr(f, "_ml_function", False):
                # MATLAB's recursion limit: 500 nested calls of functions.
                self._depth += 1
                try:
                    if self._depth > RECURSION_LIMIT:
                        raise MatlabError(RECURSION_MESSAGE,
                                          "MATLAB:recursion:MaxRecursionLimit")
                    result = f(*args, **kwargs)
                finally:
                    self._depth -= 1
            else:
                result = f(*args, **kwargs)
            if library:
                result = _nt.finish(name, typed_args, result)
                if name in _NARROWS_COMPLEX:
                    result = _real_if_zero_imag(result)
                if name in _STRING_KEEP and any(
                        isinstance(a, (Str, StrArray)) for a in typed_args):
                    result = _restring(result)
            if (nargout in (0, 1) and not getattr(f, "_ml_nargout", False)
                    and type(result) is tuple):
                return result[0]
            if isinstance(result, np.ndarray) and result.ndim == 2 \
                    and result.shape[0] == 1:
                return _normalise(result)     # a 1×n row is a row vector here
            if library and isinstance(result, np.ndarray) \
                    and result.ndim == 1 and result.size == 0:
                # A bare empty vector is no MATLAB shape: it is [] (0×0),
                # as find(0) and strfind('abc', 'z') give.
                return np.zeros((0, 0), dtype=result.dtype)
            return result
        return self.index(f, args)

    def unpack(self, value, n: int) -> tuple:
        if n == 1:
            return (value,)
        if isinstance(value, (tuple, list)) and not isinstance(
                value, (Cell, StructArray)):
            if len(value) < n:
                raise MatlabError("Too many output arguments.")
            return tuple(value[:n])
        raise MatlabError("Too many output arguments.")

    def index(self, x, args: tuple):
        out = self._index(x, args)
        if isinstance(x, np.ndarray) and x.dtype.kind == "c":
            # A piece of a complex array with no imaginary part is real:
            # a = [1+2i 3]; a(2) is 3, not 3+0i.
            if (isinstance(out, np.ndarray) and out.dtype.kind == "c"
                    and not np.any(out.imag)):
                return np.ascontiguousarray(out.real)
            if (isinstance(out, (complex, np.complexfloating))
                    and out.imag == 0):
                return (out.real if isinstance(out, np.generic)
                        else float(out.real))
        return out

    def _subsystem(self, sys, outputs, inputs):
        """``sys(i, j)``: the model from inputs ``j`` to outputs ``i``."""
        def picked(arg, n):
            if arg is COLON:
                return list(range(n))
            found = self.index(np.arange(1.0, n + 1).reshape(1, -1), (arg,))
            return [int(v) - 1 for v in np.atleast_1d(found).reshape(-1)]

        rows = picked(outputs, sys.noutputs)
        cols = picked(inputs, sys.ninputs)
        if not rows or not cols:
            raise MatlabError("A model needs at least one output and one "
                              "input.")
        if isinstance(sys, ctl.StateSpace):
            return ctl.ss(sys.A, np.asarray(sys.B)[:, cols],
                          np.asarray(sys.C)[rows, :],
                          np.asarray(sys.D)[np.ix_(rows, cols)], sys.dt)
        if isinstance(sys, ctl.TransferFunction):
            return ctl.tf([[sys.num[i][j] for j in cols] for i in rows],
                          [[sys.den[i][j] for j in cols] for i in rows],
                          sys.dt)
        raise MatlabError("Indexing into this kind of model is not "
                          "supported.")

    def _index(self, x, args: tuple):
        if isinstance(x, MapObject):
            if len(args) != 1:
                raise MatlabError("Only a single key can be given when "
                                  "indexing a containers.Map.")
            return x.get(args[0])
        if not args:
            return x
        if _is_lti(x):
            if len(args) == 2:
                return self._subsystem(x, *args)
            raise MatlabError("Indexing into a system is not supported; "
                              "use evalfr(G, s) to evaluate it.")
        if _is_sym(x):
            return _symbolic.from_objects(
                self.index(_symbolic.as_objects(x), args))
        if isinstance(x, Str):
            picked = self._pick_cell(Cell([x]), args)
            return _strarray(picked, picked.rows)
        if isinstance(x, Cell):
            picked = self._pick_cell(x, args)
            if isinstance(x, StrArray):
                return _strarray(picked, picked.rows) if picked else picked
            return picked
        if isinstance(x, StructArray):
            picked = self._pick_cell(x, args)
            return picked[0] if len(picked) == 1 else picked
        if isinstance(x, Struct) and all(_resolve(a, 1) in (1, COLON)
                                         for a in args):
            return x
        if isinstance(x, CharMatrix):
            return _chars.to_chars(self.index(x.codes(), args))
        if isinstance(x, str):
            # Index the positions, not a <U1 array: NumPy strips NULs.
            picked = self.index(np.arange(1.0, len(x) + 1), args)
            if np.ndim(picked) > 1:                 # s(:), s([1 2; 3 4])
                return _chars.to_chars(_chars.to_codes(x)[
                    np.asarray(picked, int) - 1] if np.size(picked) else picked)
            return "".join(x[int(i) - 1] for i in np.ravel(picked, order="F"))
        a = _as_array(x)
        scalar_source = a.ndim == 0
        if a.ndim == 0:
            a = a.reshape(1)
            if type(x) is int:              # a Python int is a double here
                a = a.astype(float)
        if len(args) == 1:
            arg = args[0]
            if arg is COLON:
                return _normalise(a.reshape(-1, 1, order="F")) \
                    if a.ndim >= 2 else a.reshape(-1, 1)
            flat = a.reshape(-1, order="F") if a.ndim >= 2 else a
            idx = self._indices(arg, flat.size)
            out = flat[idx]
            if scalar_source and not out.size \
                    and isinstance(arg, (bool, np.bool_, np.ndarray)) \
                    and np.asarray(arg).dtype == bool \
                    and np.asarray(arg).size == 1:
                return np.zeros((0, 0), dtype=out.dtype)  # x(false) is []
            if np.isscalar(idx) or np.ndim(idx) == 0:
                return _scalar(out)
            shape = _linear_result_shape(a, _resolve(arg, flat.size),
                                         len(idx))
            out = out.reshape(shape, order="F")
            return _normalise(out) if shape[0] == 1 and shape[1] else out
        if len(args) > 2 or a.ndim > 2:
            return self._index_nd(a, args)
        a2 = _as2d(a)
        rows = self._indices(args[0], a2.shape[0], 1)
        cols = self._indices(args[1], a2.shape[1], 2)
        out = a2[np.ix_(np.atleast_1d(rows), np.atleast_1d(cols))]
        return _normalise(out)

    def _index_nd(self, a: np.ndarray, args: tuple):
        """``A(i, j, k, …)``: one subscript per dimension, the last one
        standing for all the dimensions beyond it."""
        base = _fold(a, len(args))
        idx = [np.atleast_1d(self._indices(arg, n, k))
               for k, (arg, n) in enumerate(zip(args, base.shape,
                                                strict=False), 1)]
        return _nd(base[np.ix_(*idx)])

    def _pick_list(self, items: list, args: tuple):
        idx = self._indices(args[-1], len(items))
        if np.ndim(idx) == 0:
            return [items[int(idx)]]
        return [items[int(i)] for i in idx]

    def _cell_subscripts(self, c: Cell, args: tuple) -> tuple[list, list]:
        """``c(i, j)``'s rows and columns, 0-based; a third index must be 1."""
        if any(_resolve(a, 1) not in (1, COLON) for a in args[2:]):
            raise MatlabError("Index exceeds the array dimensions.")
        r, n = c.dims
        rows = np.atleast_1d(self._indices(args[0], r)).tolist()
        cols = np.atleast_1d(self._indices(args[1], n)).tolist()
        return rows, cols

    def _pick_cell(self, c: Cell, args: tuple) -> Cell:
        """
        ``c(...)``: a cell of the chosen elements, shaped as MATLAB's; from
        a struct array, a struct array.
        """
        r, n = c.dims
        kind = type(c)
        if len(args) > 2:
            dims = _fold_dims(_dims_of(c), len(args))
            idx = [np.atleast_1d(self._indices(arg, d)).tolist()
                   for arg, d in zip(args, dims, strict=False)]
            picked = [c[k] for k in _linear_positions(dims, idx)]
            out = kind(picked, rows=len(idx[0]))
            shape = tuple(len(i) for i in idx)
            while len(shape) > 2 and shape[-1] == 1:
                shape = shape[:-1]
            if len(shape) > 2:
                out.nd = shape
            elif not picked and shape != (0, 0):
                out.empty_dims = shape
            return out
        if len(args) == 1:
            if args[0] is COLON:
                out = kind(c, rows=len(c))
                if not len(c):
                    out.empty_dims = (0, 1)           # c(:) is a column
                return out
            idx = np.atleast_1d(self._indices(args[0], len(c))).tolist()
            given = np.asarray(_resolve(args[0], len(c)))
            shape = given.shape if given.ndim > 1 else (1, given.size)
            if given.dtype == bool:
                shape = (1, len(idx)) if shape[0] == 1 else (len(idx), 1)
            if len(shape) == 2 and 1 in shape and (r == 1) != (n == 1):
                # A vector picked from a vector keeps the vector's direction;
                # anything else has the shape of the index.
                shape = (1, len(idx)) if r == 1 else (len(idx), 1)
            column = shape[1] == 1 and shape[0] != 1
            out = kind((c[i] for i in idx), rows=shape[0] if idx else 1)
            if idx and len(shape) > 2:
                out.nd = shape
            if not idx:
                # Nothing picked: a vector keeps its orientation (1×0, 0×1);
                # an index of [] (0×0) gives 0×0.
                if given.dtype == bool or given.shape != (0, 0):
                    out.empty_dims = (0, 1) if column else (1, 0)
                if kind is StructArray:
                    out.fields = tuple(c[0]) if c else tuple(c.fields)
            return out
        rows, cols = self._cell_subscripts(c, args)
        out = kind((c[i + j * r] for j in cols for i in rows),
                   rows=len(rows))
        if not len(out) and (len(rows), len(cols)) != (0, 0):
            out.empty_dims = (len(rows), len(cols))
        if kind is StructArray and not out:
            out.fields = tuple(c[0]) if c else tuple(c.fields)
        return out

    def _indices(self, arg, n: int, position: int = 0):
        """1-based MATLAB index → 0-based numpy index, checked. With
        several subscripts ``position`` names the one that is wrong."""
        if arg is COLON:
            return np.arange(n)
        arg = _resolve(arg, n)
        if isinstance(arg, Deferred):
            arg = arg.resolve(n)
        if isinstance(arg, (Cell, Struct, StructArray)) or _is_function(arg):
            raise MatlabError(f"Unable to use a value of type "
                              f"{self.lib.f_class(arg)} as an index.",
                              "MATLAB:badsubscript")
        a = np.asarray(arg)
        if a.dtype == bool:
            if a.size > n:
                raise MatlabError("The logical index is longer than the "
                                  "array.")
            return np.nonzero(a.reshape(-1, order="F"))[0]
        if a.size and not np.all(np.isreal(a)):
            raise MatlabError("Array indices must be positive integers.")
        a = a.real if np.iscomplexobj(a) else a
        if a.size and (np.any(a < 1) or np.any(a != np.round(a))):
            raise MatlabError("Index in position 1 is invalid. Array "
                              "indices must be positive integers or "
                              "logical values.")
        if a.size and np.max(a) > n:
            if position:
                raise MatlabError(f"Index in position {position} exceeds "
                                  f"array bounds. Index must not exceed "
                                  f"{n}.", "MATLAB:badsubscript")
            raise MatlabError(f"Index exceeds the number of array elements. "
                              f"Index must not exceed {n}.")
        out = a.astype(int) - 1
        return int(out) if out.ndim == 0 else out.reshape(-1, order="F")

    def cell_index(self, c, args: tuple):
        if hasattr(c, "brace"):
            return c.brace(args)
        if isinstance(c, (Cell, list)):
            picked = (self._pick_cell(c, args) if isinstance(c, Cell)
                      else self._pick_list(c, args))
            return picked[0] if len(picked) == 1 else tuple(picked)
        raise MatlabError("Brace indexing is not supported for variables "
                          "of this type.", "MATLAB:cellRefFromNonCell")

    def cell_list(self, c, args: tuple) -> tuple:
        """``c{...}`` as a comma-separated list: always a tuple of values."""
        if hasattr(c, "brace"):
            return (c.brace(args),)
        if isinstance(c, (Cell, list)):
            picked = (self._pick_cell(c, args) if isinstance(c, Cell)
                      else self._pick_list(c, args))
            return tuple(picked)
        raise MatlabError("Brace indexing is not supported for variables "
                          "of this type.", "MATLAB:cellRefFromNonCell")

    @staticmethod
    def _list_slots(c, args: tuple) -> list[tuple]:
        """The subscripts ``c{args}`` names as an assignment target, in
        MATLAB's order (the first subscript varies fastest)."""
        if c is None:
            dims = (0, 0)
        elif isinstance(c, (Cell, StructArray)):
            dims = c.dims
        else:
            dims = (1, 1)
        sizes = ([dims[0] * dims[1]] if len(args) == 1
                 else [dims[0], dims[1]] + [1] * (len(args) - 2))
        picks = []
        for arg, size in zip(args, sizes, strict=False):
            if arg is COLON:
                picks.append(range(1, size + 1))
                continue
            arg = np.asarray(_resolve(arg, size))
            if arg.dtype == bool:
                picks.append([int(k) + 1 for k in np.flatnonzero(arg)])
            else:
                picks.append([int(k) for k in arg.ravel(order="F")])
        return [tuple(reversed(p))
                for p in itertools.product(*reversed(picks))]

    def list_count(self, c, args: tuple) -> int:
        """How many elements ``c{args}`` names, as an assignment target."""
        return len(self._list_slots(c, args))

    def list_store(self, c, args: tuple, value, n: int):
        """Store a call's outputs into ``c{args}`` (see :meth:`list_count`).
        With nothing named, a returned value still lands in ``c{1}``, as
        MATLAB's ``[varargout{1:nargout}] = f(...)`` relies on."""
        if n == 0:
            if value is None:
                return c
            return self.assign(c, [("{}", (1,))], value, owned=True)
        values = self.unpack(value, n)
        for slot, v in zip(self._list_slots(c, args), values, strict=False):
            c = self.assign(c, [("{}", slot)], v, owned=True)
        return c

    def _field_slots(self, obj, args) -> list[int]:
        """The elements (0-based) that ``s(args).f`` names as a target; an
        index past the end names an element still to be made."""
        have = 0 if obj is None or (
            isinstance(obj, np.ndarray) and obj.size == 0) else (
            len(obj) if isinstance(obj, StructArray) else 1)
        if args is None:
            return list(range(have))
        if len(args) != 1:
            raise MatlabError("A struct array list needs a single "
                              "subscript.")
        arg = args[0]
        if arg is COLON:
            return list(range(have))
        a = np.asarray(_resolve(arg, have))
        if a.dtype == bool:
            return [int(k) for k in np.nonzero(a.reshape(-1))[0]]
        if a.size and (np.any(a < 1) or np.any(a != np.round(a))):
            raise MatlabError("Array indices must be positive integers.")
        return [int(k) - 1 for k in a.reshape(-1)]

    def field_count(self, obj, args) -> int:
        """How many elements ``[s(args).f] = ...`` fills."""
        return len(self._field_slots(obj, args))

    def field_store(self, obj, args, name: str, value, n: int):
        """``[s(args).f] = value``: the call's outputs go one to each
        element's field ``f`` (see :meth:`field_count`)."""
        if n == 0:
            if value is None:
                return obj
            return self.assign(obj, [(".", name)], value, owned=True)
        values = self.unpack(value, n)
        if (args is None and isinstance(obj, Mapping)) or (
                obj is None and args is None):
            return self.assign(obj, [(".", name)], values[0], owned=True)
        for slot, v in zip(self._field_slots(obj, args), values,
                           strict=False):
            obj = self.assign(obj, [("()", (slot + 1,)), (".", name)], v,
                              owned=True)
        return obj

    def list_part(self, c, args: tuple, outs: tuple, start: int, n: int):
        """Store ``n`` of a call's outputs, from ``start``, into ``c{args}``."""
        part = outs[start:start + n]
        return self.list_store(c, args, part[0] if n == 1 else (
            part if n else None), n)

    def field(self, obj, name, call=True):
        if isinstance(obj, _cls.ClassObject):
            value = _cls.get_property(obj, name)
            if call and isinstance(value, _cls.BoundMethod):
                return value()
            return value
        if isinstance(obj, _cls.ClassDef):
            value = obj.static_member(name)
            if call and isinstance(value, _cls.BoundMethod):
                return value()
            return value
        if isinstance(obj, StructArray):
            if len(obj) == 1:
                obj = obj[0]
            else:
                return tuple(o.get(name) for o in obj)
        if isinstance(obj, Package):
            value = obj._ml_field(self, name)
            return self.value(value) if call and _is_function(value) \
                else value
        if hasattr(obj, "_ml_field"):
            return obj._ml_field(self, name)
        if isinstance(obj, Mapping):
            if name in obj:
                return obj[name]
            from .lib_sim import SimulationOutput
            if isinstance(obj, SimulationOutput) \
                    and name in ("get", "find", "who"):
                method = getattr(obj, name)
                return method() if call else method
            raise MatlabError(f"Unrecognized field name \"{name}\".")
        if isinstance(obj, MException):
            return getattr(obj, name)
        if _is_lti(obj):
            found = _lti_property(obj, name)
            if found is _MISSING:
                found = _lti_property(obj, _lti_canonical(name))
            if found is not _MISSING:
                return found
            gain = next((g for g in ("Kp", "Ki", "Kd", "Tf") if g.lower() == name.lower()
                         and hasattr(obj, g)), None)
            if name == "tuning" and hasattr(obj, "tuning"):
                gain = name             # how pidtune and mtune got there
            if gain is None:
                raise MatlabError(f"Unrecognized property or field \"{name}\".")
            return getattr(obj, gain)
        if isinstance(obj, (str, Cell, np.ndarray, np.generic, int, float, complex)):
            # Not the attributes Python gives them: [1 2 3].T is no answer.
            raise MatlabError("Dot indexing is not supported for variables of "
                              "this type.")
        if call and isinstance(obj, MapObject) and name in (
                "keys", "values", "length", "numel"):
            return getattr(obj, name)()        # m.keys is m.keys()
        try:
            return getattr(obj, name)
        except AttributeError:
            raise MatlabError(f"Unrecognized property or field "
                              f"\"{name}\".") from None

    @staticmethod
    def first_of_list(value):
        """``x = s.a`` of a struct array, or ``x = c{:}``: MATLAB keeps the
        first value of the list, and stops when there is none."""
        if type(value) is tuple:
            if not value:
                raise MatlabError("Insufficient number of outputs from "
                                  "right hand side of equal sign to satisfy "
                                  "assignment.")
            return value[0]
        return value

    @staticmethod
    def field_list(value) -> tuple:
        """A field read as a comma-separated list: ``s.a`` of a struct array
        gave one value per element (a tuple); anything else is one value."""
        return value if isinstance(value, tuple) else (value,)

    # ── assignment ──────────────────────────────────────────────

    def assign(self, obj, path: list, value, owned: bool = False):
        out = self._assign(obj, path, value, owned)
        if path and path[-1][0] == "()" and (
                type(out) is np.ndarray and out.dtype == np.complex128
                or type(out) in (complex, np.complex128)):
            out = _real_if_zero_imag(out)         # a(1) = 3 leaves a real
        return out

    def _assign(self, obj, path: list, value, owned: bool = False):
        """
        ``obj`` with ``path`` set to ``value``. Cells and structs are values
        in MATLAB, so each level written to is copied first: after
        ``b = c; b{1} = 5``, ``c`` is unchanged.

        ``owned`` is set by translated code writing back to the variable it
        read ``obj`` from. Then a level nobody else can reach — not marked
        by :func:`share` — is written in place, so growing a cell in a loop
        costs nothing per step. Everyone else gets a copy at every level.
        A numeric array is written in place the same way when the variable
        owns it (see :data:`_OWNED`).

        Below a level that had to be copied, nothing is written in place:
        whatever it holds is held by the original too.
        """
        if not path:
            return value
        if (obj is None or _is_sym(obj)) and path[0][0] == "()" and any(
                _is_sym(k) and k.free() for k in path[0][1]):
            raise MatlabError(
                "Symbolic functions such as f(x) = x^2 are not in Evans. "
                "Write f = x^2, and subs(f, x, 3) for its value at 3.")
        if owned:
            share(value)                    # it now lives inside obj too
        if hasattr(value, "_ml_graphic") and not hasattr(obj, "_ml_graphic") \
                and len(path) == 1 and path[0][0] == "()" and (
                    obj is None or _is_number(obj)
                    or isinstance(obj, np.ndarray)):
            return lib_handles.assign_into(obj, path[0][1], value, self)
        if hasattr(obj, "_ml_assign"):
            return obj._ml_assign(self, path[0][0], path[0][1], path[1:],
                                  value)
        if isinstance(obj, _cls.ClassObject):
            return _cls.assign_object(self, obj, path, value, owned)
        (kind, key), rest = path[0], path[1:]
        if isinstance(obj, (Mapping, Cell, StructArray)) and not (
                owned and isinstance(obj, _CONTAINERS) and not obj._shared):
            obj = _own(obj)
            owned = False
        if kind == ".":
            if obj is None or (isinstance(obj, np.ndarray) and obj.size == 0):
                obj = Struct()
            if isinstance(obj, StructArray) and len(obj) == 1:
                if owned and not obj[0]._shared:
                    obj = obj[0]
                else:
                    obj, owned = _own(obj[0]), False
            if isinstance(obj, Mapping):
                current = obj.get(key)
                obj[key] = self.assign(current, rest, value, owned)
                return obj
            if isinstance(obj, InputParser):
                setattr(obj, key, self.assign(getattr(obj, key, None), rest,
                                              value))
                return obj
            if isinstance(obj, PlotOptions):
                current = obj.get(key)
                setattr(obj, key, self.assign(current, rest, value))
                return obj
            if _is_lti(obj):
                if rest:
                    value = self.assign(_lti_property(obj, key), rest, value)
                return _lti_set(obj, key, value)
            if isinstance(obj, StructArray):
                raise MatlabError("Scalar structure required for this "
                                  "assignment.")
            raise MatlabError("Unable to perform assignment because dot "
                              "indexing is not supported for variables of "
                              "this type.")
        if kind == "{}":
            cell = Cell() if obj is None else obj
            if type(cell) is list:                       # varargin
                cell, owned = Cell(cell), False
            if not isinstance(cell, Cell):
                raise MatlabError("Brace assignment needs a cell array.")
            k = self._cell_slot(cell, key)
            cell[k] = self.assign(cell[k] if rest else None, rest, value,
                                  owned)
            return cell
        # ()
        if isinstance(obj, MapObject):
            if len(key) != 1:
                raise MatlabError("Only a single key can be given when "
                                  "indexing a containers.Map.")
            if rest:
                current = obj.get(key[0]) if obj._has(key[0]) else None
                obj.put(key[0], self.assign(current, rest, value))
            else:
                obj.put(key[0], share(value))
            return obj
        if (not rest and isinstance(obj, Struct)
                and isinstance(value, np.ndarray) and value.shape == (0, 0)
                and value.dtype != object):
            obj = StructArray([obj])                 # s(1) = [] on a scalar
        if (not rest and isinstance(obj, (Cell, StructArray))
                and isinstance(value, np.ndarray) and value.shape == (0, 0)
                and value.dtype != object):
            kept = self._delete_items(obj, key)      # c(2) = [] deletes
            if isinstance(obj, StrArray) and len(kept) == 1:
                return _strarray(kept, 1)            # one string is a scalar
            return kept
        if rest or isinstance(value, Mapping) or isinstance(
                obj, StructArray):
            array = StructArray() if obj is None or (
                isinstance(obj, np.ndarray) and obj.size == 0) else obj
            if isinstance(array, Struct):
                array = StructArray([array])
            if not isinstance(array, StructArray):
                raise MatlabError("Cannot index into this value with "
                                  "a field.")
            if not rest and not isinstance(value, Mapping):
                raise MatlabError(
                    f"Conversion to struct from {self.lib.f_class(value)} "
                    f"is not possible.")
            template = array[0] if array else (
                dict.fromkeys(array.fields) if array.fields else (
                    value if isinstance(value, Mapping) else {}))
            if not rest and (array or array.fields) \
                    and set(value) != set(template):
                raise MatlabError("Subscripted assignment between "
                                  "dissimilar structures.")
            k = self._cell_slot(array, key, lambda: Struct(
                {f: np.zeros((0, 0)) for f in template}))
            element = array[k]
            array[k] = (self.assign(element, rest, value, owned) if rest
                        else Struct(value))
            if rest and len(array) > 1:
                # s(2).x = 1 with a new field x: every element gets it, [].
                for i, other in enumerate(array):
                    missing = [f for f in array[k] if f not in other]
                    if missing:
                        array[i] = Struct({**other, **{
                            f: np.zeros((0, 0)) for f in missing}})
            return array
        if isinstance(obj, (Str, StrArray)):
            return self._assign_strings(obj, key, value)
        if isinstance(value, Cell) and (obj is None or (
                isinstance(obj, np.ndarray) and obj.size == 0
                and obj.dtype != object)):
            obj = Cell()                         # x = []; x(2) = {5}
        if isinstance(obj, Cell):
            if not isinstance(value, Cell):
                raise MatlabError(
                    f"Conversion to cell from {self.lib.f_class(value)} is "
                    f"not possible.")
            return self._assign_cells(obj, key, value)
        if isinstance(value, Cell) and (
                _is_number(obj) or isinstance(obj, np.ndarray)
                and obj.size and obj.dtype != object):
            raise MatlabError(
                f"Conversion to {self.lib.f_class(obj)} from cell is not "
                f"possible.")
        empty = obj is None or isinstance(obj, np.ndarray) and not obj.size
        if isinstance(value, CharMatrix) and not empty and type(
                obj) is not str and not isinstance(obj, CharMatrix):
            value = value.codes()                # numbers keep the codes
        if isinstance(obj, CharMatrix) or isinstance(value, CharMatrix):
            given = _chars.to_codes(value)
            if not (isinstance(given, np.ndarray) or _is_number(given)):
                raise MatlabError(f"Conversion to char from "
                                  f"{self.lib.f_class(value)} is not possible.")
            if np.size(given) == 1:
                given = float(np.asarray(given).reshape(-1)[0])
            return _chars.to_chars(self._assign_array(
                None if empty else _chars.to_codes(obj), key, given))
        # x = []; x(3) = 'a' makes a char, as a row (a char matrix is not
        # built this way).
        if isinstance(value, str) and not isinstance(value, Str) and (
                obj is None or isinstance(obj, np.ndarray)
                and obj.dtype == np.float64 and obj.shape in ((0,), (0, 0))) \
                and (len(key) == 1 or len(key) == 2 and key[0] is not COLON
                     and np.all(np.asarray(_resolve(key[0], 0)) == 1)):
            obj = ""
        if isinstance(obj, str) and not isinstance(obj, Str) and (
                isinstance(value, str) and not isinstance(value, Str)
                or isinstance(value, np.ndarray) and value.size == 0
                or _is_number(value) and not isinstance(
                    value, (str, complex)) and not _nt.is_typed(value)
                or isinstance(value, np.ndarray) and value.dtype.kind in
                "bf" and not np.iscomplexobj(value)):
            if len(key) == 1 and isinstance(value, str) and len(value) == 1                     and _whole(_resolve(key[0], len(obj))) == len(obj) + 1:
                return obj + value          # s(end+1) = 'c': a plain append
            # s(5) = 'e' on a char vector: edit the character codes, so
            # growing pads with char 0 as MATLAB does.
            codes = np.array([ord(c) for c in obj], dtype=float)
            if isinstance(value, str):
                value = np.array([ord(c) for c in value], dtype=float)
                if value.size == 1:
                    # A scalar, not a 1-element array: newer numpy refuses
                    # to put a sequence into one element (s(5) = 'e').
                    value = float(value[0])
            out = np.atleast_1d(self._assign_array(codes, key, value))
            return _chars.to_chars(out)
        if _is_sym(obj) or _is_sym(value):
            return self._assign_symbolic(obj, key, value)
        if isinstance(value, str) and not isinstance(value, Str) and (
                isinstance(obj, np.ndarray) and obj.dtype.kind in "biuf"
                or _is_number(obj) and not isinstance(obj, str)):
            # x(2) = 'a' in a number array stores the character's code.
            value = np.array([float(ord(c)) for c in value])
            if value.size == 1:
                value = float(value[0])
        if not owned:
            return self._assign_array(obj, key, value)
        in_place = _owned(obj)
        given = value
        if in_place and isinstance(value, np.ndarray) and \
                np.may_share_memory(obj, value):
            value = value.copy()            # a(2:5) = a(1:4)
        if in_place and _poke(obj, key, value):
            return obj
        if in_place:
            grown = _grow(obj, key, value)
            if grown is None:
                grown = _grow_matrix(obj, key, value)
            if grown is not None:
                return grown
        result = self._assign_array(obj, key, value, in_place)
        # The result is the variable's alone — obj's copy, a new array, or
        # obj itself if it was owned — unless it somehow shares memory with
        # what it was made from: then it stays unowned.
        if isinstance(result, np.ndarray) and not (
                isinstance(given, np.ndarray)
                and np.may_share_memory(result, given)) and (
                in_place or not (isinstance(obj, np.ndarray)
                                 and np.may_share_memory(result, obj))):
            _take(result)
        return result

    def _assign_symbolic(self, obj, key: tuple, value):
        """
        ``M(1, 2) = a^2``: the numbers' own assignment, done on the places
        of the elements, so growing, ``end`` and deleting all follow it.
        """
        empty = np.zeros((0, 0))
        items: list = [0]                   # place 0: what growing pads with

        def places(x):
            if x is None or np.ndim(x) and np.size(x) == 0:
                return empty
            expr = _symbolic.to_sym(x)
            if not expr.is_matrix:
                items.append(expr.expr)
                return float(len(items) - 1)
            rows, cols = expr.expr.shape
            first = len(items)
            items.extend(expr.expr)         # row by row
            return np.arange(first, first + rows * cols,
                             dtype=float).reshape(rows, cols)
        base, given = places(obj), places(value)
        out = np.asarray(self._assign_array(base, key, given))
        if out.size == 0:
            return out
        return _symbolic.from_items(out, items)

    def _assign_strings(self, obj, key: tuple, value):
        """``s(k) = "text"`` on a string scalar or array: it grows, padded
        with ``<missing>``; char and numbers are converted."""
        array = obj if isinstance(obj, StrArray) else StrArray([obj])
        if isinstance(value, np.ndarray) and value.shape == (0, 0) \
                and value.dtype != object:
            kept = self._delete_items(array, key)
            return _strarray(kept, kept.rows) if len(kept) else kept
        if isinstance(value, StrArray):
            pass
        elif isinstance(value, str):
            value = Str(value)
        elif _is_number(value) or (isinstance(value, np.ndarray)
                                   and value.dtype.kind in "fiubc"):
            value = self.lib.f_string(value)     # s(2) = 5 stores "5"
        else:
            raise MatlabError(
                f"Unable to perform assignment because value of type "
                f"'{self.lib.f_class(value)}' is not convertible to "
                f"'string'.")
        out = self._assign_cells(array, key, value)
        for i, v in enumerate(out):
            if not isinstance(v, Str):
                out[i] = Missing("")
        return _strarray(out, out.rows) if len(out) else out

    def _delete_items(self, obj, key: tuple):
        """``c(k) = []`` and ``s(k) = []`` on a cell or struct array: the
        elements are removed (a cell keeps its row or column shape; a matrix
        shape collapses to a row, as in MATLAB)."""
        kind = type(obj)
        r, n = obj.dims
        if obj.nd is not None:
            raise MatlabError("Deleting elements of an N-D cell or struct "
                              "array is not supported.")
        if kind is StructArray:
            out = self._delete_items_of(obj, key)
            out.fields = tuple(obj[0]) if obj else tuple(obj.fields)
            return out
        return self._delete_items_of(obj, key)

    def _delete_items_of(self, obj, key: tuple):
        kind = type(obj)
        r, n = obj.dims
        if len(key) == 1:
            idx = np.atleast_1d(self._indices(key[0], len(obj)))
            drop = set(int(i) for i in idx)
            kept = [v for i, v in enumerate(obj) if i not in drop]
            column = n == 1 and r > 1
            out = kind(kept, rows=len(kept) if column else 1)
            if not kept:
                out.empty_dims = (len(kept), 1) if column else (1, 0)
            return out
        if len(key) != 2:
            raise MatlabError("A null assignment can have only one "
                              "non-colon index.")
        if key[0] is COLON:
            drop = set(int(i) for i in np.atleast_1d(
                self._indices(key[1], n)))
            keep_cols = [j for j in range(n) if j not in drop]
            out = kind([obj[i + j * r] for j in keep_cols for i in range(r)],
                       rows=r)
            if not len(out):
                out.empty_dims = (r, 0)
            return out
        if key[1] is COLON:
            drop = set(int(i) for i in np.atleast_1d(
                self._indices(key[0], r)))
            keep_rows = [i for i in range(r) if i not in drop]
            out = kind([obj[i + j * r] for j in range(n) for i in keep_rows],
                       rows=len(keep_rows))
            if not len(out):
                out.empty_dims = (0, n)
            return out
        raise MatlabError("A null assignment can have only one non-colon "
                          "index.")

    def _subscript(self, arg, n: int, other: int = 0) -> np.ndarray:
        """The 0-based positions ``arg`` names along a dimension of length
        ``n`` as an assignment target (past the end is allowed: the array
        grows). A colon on an empty dimension takes ``other`` positions."""
        if arg is COLON:
            return np.arange(n if n else other)
        a = np.asarray(_resolve(arg, n))
        if a.dtype == bool:
            return np.nonzero(a.reshape(-1, order="F"))[0]
        if a.size and (np.any(a < 1) or np.any(a != np.round(a))):
            raise MatlabError("Array indices must be positive integers.")
        return a.astype(int).reshape(-1) - 1

    def _assign_cells(self, cell: Cell, key: tuple, value):
        """``c(idx) = rhs`` and ``c(i, j, ...) = rhs``: every element named
        takes the matching element of the cell ``rhs`` (a one-element cell
        goes to all of them); the cell grows if an index is past its end."""
        if isinstance(value, Cell):
            items = list(value)
            vdims = _dims_of(value)
        else:
            items, vdims = [value], (1, 1)
        if len(key) == 1:
            idx = self._subscript(key[0], len(cell), len(items))
            if len(items) != 1 and len(items) != idx.size:
                raise MatlabError(
                    "Unable to perform assignment because the left and "
                    "right sides have a different number of elements.",
                    "MATLAB:subsassignnumelmismatch")
            if idx.size:
                self._cell_slot(cell, (int(idx.max()) + 1,))
            for pos, k in enumerate(idx):
                cell[int(k)] = items[pos if len(items) > 1 else 0]
            return cell
        dims = _dims_of(cell) if len(cell) or cell.nd else (0, 0)
        dims = dims + (1,) * (len(key) - len(dims))
        vd = vdims + (1,) * (len(key) - len(vdims))
        picks = [self._subscript(a, d, vd[k] if len(items) > 1 else 1)
                 for k, (a, d) in enumerate(zip(key, dims, strict=False))]
        count = math.prod(len(p) for p in picks)
        if len(items) != 1 and (
                len(items) != count
                or [len(p) for p in picks if len(p) != 1]
                != [d for d in vd if d != 1]):
            sizes = "-by-".join(str(len(p)) for p in picks)
            right = "-by-".join(str(d) for d in vdims)
            raise MatlabError(
                f"Unable to perform assignment because the size of the "
                f"left side is {sizes} and the size of the right side is "
                f"{right}.", "MATLAB:subsassigndimmismatch")
        if not count:
            return cell
        top = tuple(int(p.max()) + 1 for p in picks)
        self._cell_slot(cell, top)               # grow to hold the corner
        shape = _dims_of(cell)
        shape = shape + (1,) * (len(key) - len(shape))
        grid = np.indices([len(p) for p in picks]).reshape(len(picks), -1,
                                                           order="F")
        for n in range(count):
            at = tuple(int(picks[d][grid[d][n]]) for d in range(len(key)))
            cell[int(np.ravel_multi_index(at, shape, order="F"))] = (
                items[n] if len(items) > 1 else items[0])
        return cell

    def _cell_slot(self, cell: Cell, key: tuple,
                   empty: Callable[[], Any] = lambda: np.zeros((0, 0))) -> int:
        """
        Where ``c{key} = v`` writes, as a linear index, growing the cell
        (or struct array) with ``empty()`` elements first if ``key`` is
        past its end.
        """
        r, n = cell.dims
        if len(key) == 1:
            k = self._grow_index(key[0], len(cell))
            if k >= len(cell):
                if r > 1 and n > 1:
                    raise MatlabError("Attempt to grow array along "
                                      "ambiguous dimension.")
                column = n == 1 and r > 1
                cell.extend(empty() for _ in range(k + 1 - len(cell)))
                cell.rows = len(cell) if column else 1
            return k
        if len(key) > 2 or cell.nd is not None:
            return self._cell_slot_nd(cell, key, empty)
        i = self._grow_index(key[0], r)
        j = self._grow_index(key[1], n)
        if i >= r or j >= n:
            grid = cell.grid()
            rows, cols = max(r, i + 1), max(n, j + 1)
            grid = [grid[a] if a < r else [] for a in range(rows)]
            grid = [row + [empty() for _ in range(cols - len(row))]
                    for row in grid]
            grown = type(cell).from_grid(grid)
            cell[:] = grown
            cell.rows = grown.rows
            r = rows
        return i + j * r

    def _cell_slot_nd(self, cell: Cell, key: tuple, empty) -> int:
        """``c{i, j, k} = v`` on or into an N-D cell, growing it as needed."""
        k = len(key)
        old = _dims_of(cell)
        if k < len(old):
            raise MatlabError("Use one subscript per dimension to assign "
                              "into an N-D cell array.")
        old = old + (1,) * (k - len(old))
        want = tuple(self._grow_index(a, d) for a, d in zip(key, old, strict=False))
        new = tuple(max(d, w + 1) for d, w in zip(old, want, strict=False))
        if new != old:
            grid = np.empty(new, dtype=object)
            for pos in range(grid.size):
                grid.reshape(-1, order="F")[pos] = empty()
            if len(cell):
                old_grid = np.empty(old, dtype=object)
                for pos, v in enumerate(cell):
                    old_grid.reshape(-1, order="F")[pos] = v
                grid[tuple(slice(0, d) for d in old)] = old_grid
            cell[:] = [grid[np.unravel_index(pos, new, order="F")]
                       for pos in range(grid.size)]
        shape = new
        while len(shape) > 2 and shape[-1] == 1:
            shape = shape[:-1]
        cell.nd = shape if len(shape) > 2 else None
        cell.rows = shape[0]
        return int(np.ravel_multi_index(want, new, order="F"))

    def _grow_index(self, arg, n: int) -> int:
        k = _resolve(arg, n)
        k = _scalar(np.asarray(k).reshape(-1)[0]) if not isinstance(
            k, (int, float)) else k
        if k < 1 or int(k) != k:
            raise MatlabError("Array indices must be positive integers.")
        return int(k) - 1

    def _assign_array(self, obj, key: tuple, value, in_place: bool = False):
        """
        ``obj(key) = value``. ``obj`` is copied first, unless ``in_place``:
        then the write goes into ``obj``'s memory where it can (no growing,
        deleting or change of class), and nothing is written before every
        check has passed, so a failed write leaves ``obj`` as it was.
        """
        was_row = obj is None or (isinstance(obj, np.ndarray) and obj.ndim
                                  == 1) or _is_number(obj)
        if obj is None:
            a = np.zeros(0)
        elif _is_number(obj):
            # A Python int is a MATLAB double, not an int64 (x = 5; x(2) = 7).
            a = (np.array([obj], dtype=float) if type(obj) is int
                 else np.array([obj]))
        else:
            a = obj if in_place else np.array(obj, copy=True)
        v = value
        delete = isinstance(v, np.ndarray) and v.size == 0
        if not delete:
            v = np.asarray(v)
            # MathWorks, "Indexed Assignment": the new values take the
            # class of the array they go into.
            blank = obj is None or (a.dtype == np.float64
                                    and a.shape in ((0,), (0, 0)))
            kind = a.dtype.kind
            if kind in "fiub" and v.dtype.kind in "fiubc":
                if blank:                # nothing there yet: x = []
                    if type(value) is not int:
                        a = a.astype(v.dtype)
                    else:
                        v = v.astype(float)
                elif _nt.num_class(a) in _nt.INTS:
                    v = np.asarray(_nt.cast(v, _nt.num_class(a)))
                elif kind == "b":
                    if v.dtype != bool:
                        if np.iscomplexobj(v) or np.any(v != v):
                            raise MatlabError(
                                "NaN's and complex values cannot be "
                                "converted to logicals.")
                        v = v != 0
                elif kind == "f":
                    if np.iscomplexobj(v):
                        a = a.astype(np.result_type(a.dtype, np.complex64))
                    v = v.astype(a.dtype)
                else:                    # an integer array of no MATLAB class
                    a = a.astype(complex if np.iscomplexobj(v) else float)
            elif np.iscomplexobj(v) and not np.iscomplexobj(a):
                a = a.astype(complex)
        if len(key) > 2 or (len(key) == 2 and a.ndim > 2):
            return self._assign_nd(a, key, v, delete)
        if len(key) == 1:
            arg = key[0]
            if a.ndim > 2 or (a.ndim == 2 and min(a.shape) > 1):
                flat = a.reshape(-1, order="F")
                try:
                    idx = self._indices(arg, flat.size)
                except MatlabError as exc:
                    if not delete and str(exc).startswith(
                            "Index exceeds the number of array elements"):
                        raise MatlabError(
                            "Attempt to grow array along ambiguous "
                            "dimension.") from None
                    raise
                if delete:
                    out = _deleted(flat, idx)
                    if out.size == 0:        # every element: a 1×0 (A(:) 0×0)
                        return np.zeros((0, 0) if arg is COLON else (1, 0),
                                        dtype=a.dtype)
                    return out
                _check_count(v, idx)
                flat[idx] = v.reshape(-1) if v.size > 1 else v
                return flat.reshape(a.shape, order="F")
            column = a.ndim == 2 and a.shape[1] == 1 and a.shape[0] > 1
            flat = a.reshape(-1)
            if arg is COLON:
                idx = np.arange(flat.size)
            else:
                raw = _resolve(arg, flat.size)
                r = np.asarray(raw)
                if r.dtype == bool:
                    idx = np.nonzero(r.reshape(-1))[0]
                else:
                    if r.size and (np.any(r < 1) or np.any(r != np.round(r))):
                        raise MatlabError("Array indices must be positive "
                                          "integers.")
                    idx = r.astype(int).reshape(-1) - 1 if r.ndim else \
                        int(r) - 1
            if delete:
                out = _deleted(flat, idx)
                if out.size == 0:
                    # Every element gone: 1×0, or 0×1 of a column; x(:) = []
                    # alone empties to 0×0.
                    shape = (0, 0) if arg is COLON else (
                        (0, 1) if column else (1, 0))
                    return np.zeros(shape, dtype=flat.dtype)
                return out.reshape(-1, 1) if column else out
            _check_count(v, idx)
            top = int(np.max(idx)) + 1 if np.size(idx) else 0
            if top > flat.size:
                grown = np.zeros(top, dtype=flat.dtype)
                grown[:flat.size] = flat
                flat = grown
            flat[idx] = v.reshape(-1) if v.size > 1 else v
            return flat.reshape(-1, 1) if column else flat
        a2 = _as2d(a) if a.size else np.zeros((0, 0), dtype=a.dtype)
        r_arg, c_arg = key[0], key[1]
        vr, vc = _shape(value)

        def dim_index(arg, n, other_len):
            if arg is COLON:
                return np.arange(n if n else other_len)
            raw = np.asarray(_resolve(arg, n))
            if raw.dtype == bool:
                return np.nonzero(raw.reshape(-1))[0]
            if raw.size and (np.any(raw < 1) or np.any(raw != np.round(raw))):
                raise MatlabError("Array indices must be positive integers.")
            return np.atleast_1d(raw.astype(int).reshape(-1) - 1)

        rows = dim_index(r_arg, a2.shape[0], vr)
        cols = dim_index(c_arg, a2.shape[1], vc)
        if delete:
            if r_arg is COLON:
                out = _deleted(a2, cols, axis=1)
            elif c_arg is COLON:
                out = _deleted(a2, rows, axis=0)
            else:
                raise MatlabError("A null assignment can delete only whole "
                                  "rows or columns.")
            return _normalise_row(out, was_row)
        if v.size != 1:
            left = [d for d in (len(rows), len(cols)) if d != 1]
            if left != [d for d in (vr, vc) if d != 1]:
                raise MatlabError(
                    f"Unable to perform assignment because the size of the "
                    f"left side is {len(rows)}-by-{len(cols)} and the size "
                    f"of the right side is {vr}-by-{vc}.",
                    "MATLAB:subsassigndimmismatch")
        need_r = max(a2.shape[0], int(rows.max()) + 1 if rows.size else 0)
        need_c = max(a2.shape[1], int(cols.max()) + 1 if cols.size else 0)
        if (need_r, need_c) != a2.shape:
            grown = np.zeros((need_r, need_c), dtype=a2.dtype)
            grown[:a2.shape[0], :a2.shape[1]] = a2
            a2 = grown
        block = v if v.size <= 1 else v.reshape(len(rows), len(cols))
        a2[np.ix_(rows, cols)] = block
        return _normalise_row(a2, was_row)

    def _assign_nd(self, a: np.ndarray, key: tuple, v, delete: bool):
        """``A(i, j, k, …) = v``, growing ``A`` with zeros; ``= []`` deletes."""
        k = len(key)
        base = a if a.ndim > 2 else (
            _as2d(a) if a.size else np.zeros((0, 0), dtype=a.dtype))
        original = base.shape
        folded = k < base.ndim
        if folded:
            base = _fold(base, k)
        elif k > base.ndim:
            base = base.reshape(base.shape + (1,) * (k - base.ndim))
        dims = base.shape
        if delete:
            keep = [i for i, arg in enumerate(key) if arg is not COLON]
            if len(keep) != 1:
                raise MatlabError("A null assignment can have only one "
                                  "non-colon index.")
            axis = keep[0]
            idx = np.atleast_1d(self._indices(key[axis], dims[axis]))
            return _nd(_deleted(base, idx, axis=axis))
        vdims = _dims_of(v)
        vdims = vdims + (1,) * (k - len(vdims))
        idxs = []
        for i, (arg, n) in enumerate(zip(key, dims, strict=False)):
            if arg is COLON:
                idxs.append(np.arange(n if n else vdims[i]))
                continue
            raw = np.asarray(_resolve(arg, n))
            if raw.dtype == bool:
                idxs.append(np.nonzero(raw.reshape(-1, order="F"))[0])
                continue
            if raw.size and (np.any(raw < 1) or np.any(raw != np.round(raw))):
                raise MatlabError("Array indices must be positive integers.")
            idxs.append(np.atleast_1d(raw.astype(int).reshape(-1) - 1))
        need = tuple(max(n, int(ix.max()) + 1 if ix.size else 0)
                     for n, ix in zip(dims, idxs, strict=False))
        if need != dims:
            if folded:
                raise MatlabError("Attempt to grow array along ambiguous "
                                  "dimension.")
            grown = np.zeros(need, dtype=base.dtype)
            grown[tuple(slice(0, n) for n in dims)] = base
            base = grown
        lens = tuple(len(ix) for ix in idxs)
        if v.size == 1:
            base[np.ix_(*idxs)] = v.reshape(-1)[0]
        elif v.size == math.prod(lens):
            base[np.ix_(*idxs)] = v.reshape(-1, order="F").reshape(
                lens, order="F")
        else:
            raise MatlabError("Unable to perform assignment because the "
                              "indices on the left side are not compatible "
                              "with the size of the right side.")
        if folded:
            base = base.reshape(original, order="F")
        return _nd(base)

    # ── construction ────────────────────────────────────────────

    def concat(self, rows: list[list]):
        flat = [x for row in rows for x in row]
        if any(isinstance(x, Deferred) for x in flat):
            return Deferred(lambda n: self.concat(
                [[_resolve(x, n) for x in row] for row in rows]))
        if not flat:
            return np.zeros((0, 0))
        if any(hasattr(x, "ml_class") and (hasattr(x, "ml_vec") or hasattr(
                x, "brace")) for x in flat):
            return concat_objects(rows)
        if any(_is_sym(x) for x in flat):
            return _symbolic.concat(rows)
        if any(_is_function(x) for x in flat):
            if len(flat) == 1:
                return flat[0]          # [@sin] is the handle
            raise MatlabError("Nonscalar arrays of function handles are "
                              "not allowed; use cell arrays instead.")
        if any(isinstance(x, MapObject) for x in flat):
            return _concat_maps(rows)
        if any(_is_lti(x) for x in flat):
            rows = [[x for x in row if _is_lti(x) or np.size(x)] for row in rows]
            rows = [row for row in rows if row]
            if len(rows) == len(rows[0]) == 1:
                return rows[0][0]
            from ..core.interconnect import joined
            try:
                return joined(rows)
            except (ValueError, TypeError) as exc:
                raise MatlabError(f"Joining models: {exc}") from None
        if any(isinstance(x, (Str, StrArray)) for x in flat) \
                and not any(isinstance(x, Cell) and not isinstance(
                    x, StrArray) for x in flat):
            grid = []
            for row in rows:
                parts = [g for g in (_string_grid(x) for x in row)
                         if g and g[0]]
                if not parts:
                    continue
                if len({len(p) for p in parts}) > 1:
                    raise MatlabError("Dimensions of arrays being "
                                      "concatenated are not consistent.")
                grid += [sum((p[i] for p in parts), [])
                         for i in range(len(parts[0]))]
            out = StrArray.from_grid(grid)
            return _strarray(out, out.rows)
        if any(isinstance(x, Cell) and x.nd is not None for x in flat):
            return _concat_nd_cells(rows)
        if any(isinstance(x, (Cell,)) for x in flat):
            # [a, b; c] joins the cells' tables side by side, then stacks
            # the rows; a value that is not a cell joins as one element.
            grid: list[list] = []
            stacked = []                    # (rows, columns) of each row
            for row in rows:
                parts = []
                for x in row:
                    if isinstance(x, Cell):
                        if x or x.dims != (0, 0):   # a 0×0 cell is nothing
                            parts.append((*x.dims, x.grid()))
                    elif isinstance(x, np.ndarray) and x.shape == (0, 0):
                        continue                    # [c, []] is c
                    else:
                        parts.append((1, 1, [[x]]))
                if not parts:
                    continue
                if len({p[0] for p in parts}) > 1:
                    raise MatlabError("Dimensions of arrays being "
                                      "concatenated are not consistent.")
                stacked.append((parts[0][0], sum(p[1] for p in parts)))
                grid += [sum((p[2][i] for p in parts), [])
                         for i in range(parts[0][0])]
            if len({c for _, c in stacked}) > 1:
                raise MatlabError("Dimensions of arrays being concatenated "
                                  "are not consistent.")
            out = Cell.from_grid(grid)
            if not out and stacked:
                shape = (sum(r for r, _ in stacked), stacked[0][1])
                if shape != (0, 0):
                    out.empty_dims = shape
            return out
        if any(isinstance(x, (Struct, StructArray)) for x in flat):
            # [s; t] stacks and [s, t] joins, as with cells; [] joins as
            # nothing, so s = []; s = [s, t] grows a struct array.
            grid = []
            for row in rows:
                parts = []
                for x in row:
                    if isinstance(x, StructArray):
                        if x:
                            parts.append(x.grid())
                    elif isinstance(x, Struct):
                        parts.append([[x]])
                    elif not (isinstance(x, np.ndarray) and x.size == 0):
                        raise MatlabError(
                            f"Conversion to struct from "
                            f"{self.lib.f_class(x)} is not possible.")
                if not parts:
                    continue
                if len({len(p) for p in parts}) > 1:
                    raise MatlabError("Dimensions of arrays being "
                                      "concatenated are not consistent.")
                grid += [sum((p[i] for p in parts), [])
                         for i in range(len(parts[0]))]
            names = {frozenset(s) for row in grid for s in row}
            if len(names) > 1:
                raise MatlabError("Names of fields in structure arrays being "
                                  "concatenated do not match.")
            if len(grid) == 1 and len(grid[0]) == 1:
                return grid[0][0]
            return StructArray.from_grid(grid)
        if any(isinstance(x, CharMatrix) for x in flat) and any(
                isinstance(x, (str, CharMatrix)) for x in flat):
            return self._concat_char_matrices(rows)
        if any(isinstance(x, str) for x in flat):
            texts = ["".join(_as_text(x) for x in row) for row in rows if row]
            texts = [t for t in texts if t] or texts[:1]
            if len(texts) == 1:
                return texts[0]
            if len({len(t) for t in texts}) > 1:
                raise MatlabError("Dimensions of arrays being concatenated "
                                  "are not consistent.")
            return CharMatrix(texts)
        if any(_is_nd(x) for x in flat):
            return self.cat_arrays(1, [self.cat_arrays(2, row)
                                       for row in rows if row])
        blocks = []
        cls = _nt.dominant(flat)
        for row in rows:
            parts = [_as2d(_nt.cast(x, cls) if cls else x)
                     for x in row if not _is_0x0(x)]
            if not parts:
                continue
            try:
                blocks.append(np.hstack(parts))
            except ValueError:
                raise MatlabError("Dimensions of arrays being concatenated "
                                  "are not consistent.") from None
        if not blocks:
            return np.zeros((0, 0))
        try:
            out = np.vstack(blocks)
        except ValueError:
            raise MatlabError("Dimensions of arrays being concatenated are "
                              "not consistent.") from None
        if not cls:
            out = _float_array(out)
        if out.shape[0] == 1 and out.shape[1]:
            return out.reshape(-1)
        return out

    def cat_arrays(self, dim: int, parts):
        """``cat(dim, parts…)`` for numeric and logical values."""
        arrs = [x for x in parts if not _is_0x0(x)]
        if not arrs:
            return np.zeros((0, 0))
        n = max(dim, *(len(_dims_of(x)) for x in arrs))
        try:
            out = np.concatenate([_padded(x, n) for x in arrs],
                                 axis=dim - 1)
        except ValueError:
            raise MatlabError("Dimensions of arrays being concatenated are "
                              "not consistent.") from None
        return _nd(_float_array(out))

    @staticmethod
    def cell(rows: list[list]) -> Cell:
        return Cell.from_grid(rows)

    @staticmethod
    def varargs(values) -> Cell:
        """``varargin``: a 1×n cell (0×0 when no argument was passed)."""
        return Cell(values)

    def colon(self, start, step, stop):
        if _any_deferred(start, step, stop):
            return _defer(self.colon, start, step, stop)
        if any(isinstance(v, (Datetime, Duration, CalDuration))
               for v in (start, step, stop)):
            return time_colon(start, step, stop)
        for v in (start, step, stop):
            if isinstance(v, (Cell, Struct, StructArray)) or _is_function(v):
                raise MatlabError(f"Undefined function 'colon' for input "
                                  f"arguments of type "
                                  f"'{self.lib.f_class(v)}'.",
                                  "MATLAB:UndefinedFunction")
        cls = _nt.dominant((start, step, stop))
        chars = (type(start) is str and type(stop) is str
                 and len(start) == 1 and len(stop) == 1)
        start, step, stop = (ord(v) if type(v) is str and len(v) == 1 else v
                             for v in (start, step, stop))
        start, step, stop = (_scalar_of(start), _scalar_of(step),
                             _scalar_of(stop))
        if any(isinstance(v, (complex, np.complexfloating))
               for v in (start, step, stop)):
            print("Warning: a colon range uses only the real parts of its "
                  "ends and step.")
            start, step, stop = (v.real if isinstance(
                v, (complex, np.complexfloating)) else v
                for v in (start, step, stop))
        if step == 0 or (step > 0 and start > stop) or (step < 0
                                                        and start < stop):
            out = np.zeros((1, 0))        # 1:0 is 1×0, not 0×0
        else:
            n = int(math.floor((stop - start) / step + 1e-10)) + 1
            out = start + step * np.arange(n, dtype=float)
            ints = all(float(v) == int(v) for v in (start, step, stop)
                       if math.isfinite(v))
            if n > 1 and not ints and math.isfinite(stop):
                # MATLAB builds the elements from both ends, so the last is
                # the limit itself when the step reaches it: 0:0.1:0.3 ends
                # at 0.3, never 0.30000000000000004.
                last = start + step * (n - 1)
                if abs(last - stop) <= abs(step) * 1e-9:
                    k = np.arange(n)
                    half = k > (n - 1) / 2
                    out[half] = stop - step * (n - 1 - k[half])
        if chars:                                  # 'a':'e' is 'abcde'
            return "".join(chr(int(c)) for c in out.reshape(-1))
        return _nt.cast(out, cls) if cls else out

    # ── statements ──────────────────────────────────────────────

    def show(self, name: str, value) -> None:
        if isinstance(value, StructArray) and len(value) == 1 \
                and value.nd is None:
            value = value[0]                    # a 1×1 struct array
        if isinstance(value, np.ndarray) and value.ndim > 2 and value.size:
            print(_nd_text(value, name) + "\n")
            return
        if isinstance(value, _cls.ClassObject):
            _cls.show_object(self, name, value)
            return
        if isinstance(value, np.ndarray) and value.size == 0 and (
                value.ndim > 2 or value.shape != (0, 0)
                or _nt.num_class(value)):
            # 0×3 is not []: MATLAB gives the size and class.
            print(f"{name} =\n\n  {_empty_text(value)}\n")
            return
        if hasattr(value, "_ml_graphic") and not isinstance(value, int):
            print(f"{name} =\n\n{lib_handles.shown(self, value)}\n")
            return
        text = display(value)
        if isinstance(value, (StrArray, CharMatrix)):
            print(f"{name} =\n\n{text}\n")
        elif "\n" in text or (isinstance(value, np.ndarray) and value.size > 1) \
                or _is_lti(value) or _is_sym(value) or isinstance(value, Str) \
                or (isinstance(value, Struct) and value):
            body = "\n".join(
                line if _SCALE_HEAD.match(line) or not line else "    " + line
                for line in text.splitlines())
            print(f"{name} =\n\n{body}\n")
        else:
            print(f"{name} = {text}")

    def bare(self, name: str, glob: dict, loc: dict, echo: bool) -> None:
        """
        A name alone as a statement. A variable shows itself, ``x = 5``, as
        in MATLAB; a function runs and its result becomes ``ans``.
        """
        target = self.lookup(name, glob, loc)
        key = _ns_key(name)
        scope = loc if key in loc else glob
        if scope.get(key) is target \
                and target is not self.base.get(key, object()) \
                and (not _is_function(target)
                     or name not in self.script_functions):
            # (a handle held in a variable shows itself, ``p = @(x)x+1``)
            if echo:
                self.show(name, target)
            return
        if _is_function(target):
            self.statement(self.call(target, (), nargout=0), echo)
        else:
            self.statement(target, echo)

    @staticmethod
    def set_outer(name: str, glob: dict, loc: dict, result):
        """``set(G, ...)`` as a statement where ``G`` was made before this
        script: a changed model replaces it."""
        if isinstance(result, _InPlace):
            (loc if name in loc else glob)[name] = result.sys

    @staticmethod
    def set_target(current, result):
        """The new value of ``G`` after the statement ``set(G, ...)``."""
        return result.sys if isinstance(result, _InPlace) else current

    @staticmethod
    def _concat_char_matrices(rows):
        """``[A, B; C]`` where some part is a char matrix: parts side by
        side need the same number of rows, stacked ones the same width."""
        blocks: list[list[str]] = []
        for row in rows:
            parts = []
            for x in row:
                if isinstance(x, CharMatrix):
                    parts.append(list(x.rows))
                elif isinstance(x, np.ndarray) and x.size == 0:
                    continue
                else:
                    parts.append([str(_as_text(x))])
            parts = [p for p in parts if p != [""]] or parts[:1]
            if not parts:
                continue
            if len({len(p) for p in parts}) > 1:
                raise MatlabError("Dimensions of arrays being concatenated "
                                  "are not consistent.")
            blocks.append(["".join(p[k] for p in parts)
                           for k in range(len(parts[0]))])
        blocks = [b for b in blocks if b != [""]] or blocks[:1]
        out = [line for b in blocks for line in b]
        if len({len(t) for t in out}) > 1:
            raise MatlabError("Dimensions of arrays being concatenated "
                              "are not consistent.")
        return out[0] if len(out) == 1 else CharMatrix(out)

    def statement(self, value, echo: bool) -> None:
        if value is None or isinstance(value, _InPlace):
            return
        if type(value) is tuple:
            # A comma-separated list (c{:}, s.a) as a statement: each value
            # is shown as its own ans.
            for each in value:
                self.statement(each, echo)
            return
        self.ns["ans"] = share(value)
        if echo:
            self.show("ans", value)

    @staticmethod
    def truth(x) -> bool:
        if x is None:
            return False
        if isinstance(x, str):
            return bool(x)
        if isinstance(x, np.ndarray):
            _no_nan(x)
            return bool(x.size) and bool(np.all(x != 0))
        if isinstance(x, (Cell, StructArray)):
            raise MatlabError("Conversion to logical from cell is not "
                              "possible.")
        if isinstance(x, Struct):
            raise MatlabError("Conversion to logical from struct is not "
                              "possible.")
        _no_nan(x)
        return bool(x)

    @classmethod
    def truth_sc(cls, x) -> bool:
        """An operand of ``&&`` or ``||``: it must be one value (a scalar
        or a one-element char), unlike an ``if`` condition, where an empty
        array is false and an array is true when all of it is."""
        if x is None or (isinstance(x, np.ndarray) and x.size != 1) or (
                isinstance(x, str) and len(x) != 1 and not isinstance(
                    x, Str)):
            raise MatlabError("Operands to the || and && operators must be "
                              "convertible to logical scalar values.",
                              "MATLAB:nonLogicalConversion")
        return cls.truth(x)

    @staticmethod
    def empty_loop_var():
        """What ``k`` holds after ``for k = 1:0``: an empty row."""
        return np.zeros((1, 0))

    @classmethod
    def iterate(cls, x):
        # The loop variable holds what the loop hands it: mark it shared.
        return [share(v) for v in cls._columns(x)]

    @staticmethod
    def _columns(x):
        if x is None:
            return []
        if _is_sym(x):
            return _symbolic.columns(x)
        if isinstance(x, np.ndarray):
            if x.ndim > 2:                     # columns of A(:,:)
                x = _as2d(x)
            if x.ndim <= 1:
                return [_scalar(v) for v in x]
            if x.shape[0] == 1:
                return [_scalar(v) for v in x[0]]
            return [x[:, k:k + 1] for k in range(x.shape[1])]
        if hasattr(x, "ml_vec") and hasattr(x, "a"):
            return [x._new(x.a[:, k:k + 1]) for k in range(x.a.shape[1])]
        if isinstance(x, CharMatrix):
            return [_chars.to_chars(c) for c in x.codes().T[:, :, None]]
        if isinstance(x, StrArray):
            r = x.dims[0]
            return [_strarray(x[k:k + r], r) for k in range(0, len(x), r)] \
                if r else []
        if isinstance(x, Cell):
            # A for loop takes a cell a column at a time, as a matrix.
            r = x.dims[0]
            return [Cell(x[k:k + r], rows=r) for k in range(0, len(x), r)]
        if isinstance(x, StructArray):
            r = x.dims[0]
            if r <= 1:
                return list(x)
            return [StructArray(x[k:k + r], rows=r)
                    for k in range(0, len(x), r)]
        if isinstance(x, Str):
            return [x]                # for k = "abc" runs once
        if isinstance(x, str):
            return list(x)
        return [x]

    share = staticmethod(share)

    @staticmethod
    def capture(scope: dict, names: tuple) -> tuple:
        """
        The values an anonymous function captures, when it is made.

        MATLAB's ``@(x) a*x`` keeps the value ``a`` had then; a later
        ``a = 10`` does not change it. A Python lambda would read ``a`` when
        called. A name with no value yet is captured as ``None``.
        """
        return tuple(share(scope.get(n, _UNBOUND)) for n in names)

    def capture_dyn(self, glob: dict, loc: dict, names: tuple) -> dict:
        """
        The workspace variables an anonymous function's body names that the
        script did not make itself (made at the prompt, say), as they are
        when the handle is made. A function or a variable made later is not
        among them.
        """
        out = {}
        for n in names:
            key = _ns_key(n)
            if loc is not glob and key in loc:
                out[n] = share(loc[key])
            elif loc is not glob and n in loc.get("_loaded", ()):
                out[n] = share(loc["_loaded"][n])
            elif key in glob:
                value = glob[key]
                if value is not self.base.get(key, object()) \
                        and not (_is_function(value)
                                 and n in self.script_functions):
                    out[n] = share(value)
        return out

    @staticmethod
    def bound(value, name: str):
        """A captured name's value; an error if it had none when captured."""
        if value is _UNBOUND:
            from .matlab_names import missing_message
            raise MatlabError(missing_message(name))
        return value

    def case_matches(self, subject, value) -> bool:
        if isinstance(value, Cell):
            return any(self.case_matches(subject, v) for v in value)
        if isinstance(subject, str) or isinstance(value, str):
            return isinstance(subject, str) and isinstance(value, str) \
                and subject == value
        try:
            return bool(np.all(np.asarray(subject) == np.asarray(value)))
        except Exception:                                # noqa: BLE001
            return False

    # ── operators ───────────────────────────────────────────────

    @_symbolic_aware("plus")
    @_typed_binary
    def plus(self, a, b):
        a, b = _expand_siso_model(a, b)
        return self._arith(a, b, lambda x, y: x + y)

    @_symbolic_aware("minus")
    @_typed_binary
    def minus(self, a, b):
        a, b = _expand_siso_model(a, b)
        return self._arith(a, b, lambda x, y: x - y)

    @_symbolic_aware("times")
    @_typed_binary
    def times(self, a, b):
        return self._arith(a, b, lambda x, y: x * y)

    @_symbolic_aware("rdivide")
    @_typed_binary
    def rdivide(self, a, b):
        return self._arith(a, b, _divide)

    @_symbolic_aware("ldivide")
    @_typed_binary
    def ldivide(self, a, b):
        return self._arith(a, b, lambda x, y: _divide(y, x))

    @_symbolic_aware("power")
    @_typed_binary
    def power(self, a, b):
        return self._arith(a, b, _power)

    @_symbolic_aware("mtimes")
    @_typed_binary
    def mtimes(self, a, b):
        if _any_deferred(a, b):
            return _defer(self.mtimes, a, b)
        a, b = _coerce(a, b)
        if isinstance(a, np.ndarray) and isinstance(b, np.ndarray) \
                and a.size != 1 and b.size != 1:
            # Empty matrices too: zeros(3,0) * zeros(0,2) is zeros(3,2).
            if _is_nd(a) or _is_nd(b):
                raise MatlabError("Arguments must be 2-D, or at least one "
                                  "argument must be scalar. Use .* for "
                                  "elementwise multiplication.")
            A, B = _as2d(a), _as2d(b)
            if A.shape[1] != B.shape[0]:
                raise MatlabError(
                    f"Incorrect dimensions for matrix multiplication: "
                    f"{A.shape[0]}×{A.shape[1]} * {B.shape[0]}×{B.shape[1]}. "
                    f"Use .* for elementwise multiplication.")
            return _normalise(A @ B)
        if _is_lti(a) and _is_lti(b):
            # A SISO model times a MIMO one is expanded like a scalar:
            # G*H is G*I*H with I as large as H has outputs (or inputs).
            def expand(s, n):
                if isinstance(s, ctl.TransferFunction):
                    num, den = s.num[0][0], s.den[0][0]
                    return ctl.TransferFunction(
                        [[num if i == j else [0.0] for j in range(n)]
                         for i in range(n)],
                        [[den] * n for _ in range(n)], s.dt)
                from scipy.linalg import block_diag
                return ctl.StateSpace(
                    block_diag(*[s.A] * n) if s.A.size else s.A,
                    block_diag(*[s.B] * n) if s.A.size else np.zeros((0, n)),
                    block_diag(*[s.C] * n) if s.A.size else np.zeros((n, 0)),
                    block_diag(*[s.D] * n), s.dt)
            if b.noutputs == 1 and b.ninputs == 1 and a.ninputs > 1:
                b = expand(b, a.ninputs)
            elif a.noutputs == 1 and a.ninputs == 1 and b.noutputs > 1:
                a = expand(a, b.noutputs)
        return a * b

    @_symbolic_aware("mrdivide")
    @_typed_binary
    def mrdivide(self, a, b):
        if _any_deferred(a, b):
            return _defer(self.mrdivide, a, b)
        a, b = _coerce(a, b)
        if isinstance(b, np.ndarray) and b.size > 1:
            A, B = _as2d(a), _as2d(b)
            if A.shape[1] != B.shape[1]:
                raise MatlabError("Matrix dimensions must agree.",
                                  "MATLAB:dimagree")
            x = np.linalg.lstsq(B.T, A.T, rcond=None)[0].T
            return _normalise(x)
        return _divide(a, b)

    @_symbolic_aware("mldivide")
    @_typed_binary
    def mldivide(self, a, b):
        a, b = _coerce(a, b)
        if isinstance(a, np.ndarray) and a.size > 1:
            A, B = _as2d(a), _as2d(b)
            if B.shape[0] == 1 and A.shape[0] > 1:
                B = B.T
            if A.shape[0] != B.shape[0]:
                raise MatlabError("Arrays have incompatible sizes for this "
                                  "operation.", "MATLAB:dimagree")
            if A.shape[0] == A.shape[1]:
                try:
                    x = np.linalg.solve(A, B)
                except np.linalg.LinAlgError:
                    # Exactly singular: MATLAB warns and goes on with the
                    # LU factors, so the answer is NaN or Inf.
                    import warnings

                    import scipy.linalg
                    print("Warning: Matrix is singular to working "
                          "precision.")
                    with warnings.catch_warnings(), np.errstate(all="ignore"):
                        warnings.simplefilter("ignore")
                        lu = scipy.linalg.lu_factor(A, check_finite=False)
                        x = scipy.linalg.lu_solve(lu, B, check_finite=False)
            else:
                x = _basic_solution(A, B)
            return _normalise(x)
        return _divide(b, a)

    @_symbolic_aware("mpower")
    @_typed_binary
    def mpower(self, a, b):
        if _any_deferred(a, b):
            return _defer(self.mpower, a, b)
        a, b = _coerce(a, b)
        if _is_lti(a):
            if _is_lti(b) or np.size(b) != 1 or isinstance(
                    b, (str, Cell, Struct, StructArray)):
                raise MatlabError("A system can only be raised to an "
                                  "integer power.")
            if float(b) != int(b):
                raise MatlabError("A system can only be raised to an "
                                  "integer power.")
            return a ** int(b)
        if isinstance(b, np.ndarray) and b.size > 1:
            B = _as2d(b)
            if isinstance(a, np.ndarray) and a.size > 1:
                raise MatlabError(
                    "Only a square matrix can be raised to a power, and the "
                    "power must be a scalar. For each element on its own, "
                    "use .^", "MATLAB:dimagree")
            if B.shape[0] != B.shape[1]:
                raise MatlabError("Only a square matrix can be raised to a "
                                  "power. For each element on its own, use .^")
            # s^A = expm(log(s) A)
            import scipy.linalg
            vals, vecs = np.linalg.eig(B)
            with np.errstate(divide="ignore", invalid="ignore"):
                if np.linalg.cond(vecs) < 1e8:
                    out = vecs @ np.diag(complex(a) ** vals) @                         np.linalg.inv(vecs)
                else:                      # defective: no eigenbasis
                    out = scipy.linalg.expm(np.log(complex(a)) * B)
            return _normalise(_real_if_exact(out))
        if isinstance(a, np.ndarray) and a.size > 1:
            A = _as2d(a)
            if A.shape[0] != A.shape[1]:
                raise MatlabError("Only a square matrix can be raised to a "
                                  "power. For each element on its own, use .^")
            if float(np.real(b)) == int(np.real(b)) and not np.imag(b):
                return np.linalg.matrix_power(A, int(np.real(b)))
            # A^p = V D^p V^-1; a negative eigenvalue makes D^p complex.
            vals, vecs = np.linalg.eig(A)
            with np.errstate(divide="ignore", invalid="ignore"):
                out = vecs @ np.diag(vals.astype(complex) ** b) @                     np.linalg.inv(vecs)
            return _normalise(_real_if_exact(out))
        return _power(a, b)

    def _arith(self, a, b, op):
        if _any_deferred(a, b):
            return _defer(lambda x, y: op(x, y), a, b)
        for x in (a, b):
            if isinstance(x, (Cell, Struct, StructArray))                     and not isinstance(x, StrArray):
                # numpy would read a cell as the array of its contents
                raise MatlabError(f"Operator is not supported for operands "
                                  f"of type '{self.lib.f_class(x)}'.")
        a, b = _coerce(a, b)
        if _is_nd(a) or _is_nd(b):
            return _broadcast_nd(a, b, op)
        if isinstance(a, np.ndarray) and isinstance(b, np.ndarray) \
                and a.size > 1 and b.size > 1 and _shape(a) != _shape(b):
            sa, sb = _shape(a), _shape(b)
            compatible = all(x == y or x == 1 or y == 1
                             for x, y in zip(sa, sb, strict=False))
            if not compatible:
                raise MatlabError(f"Arrays have incompatible sizes for this "
                                  f"operation: {sa[0]}×{sa[1]} and "
                                  f"{sb[0]}×{sb[1]}.")
            return _normalise(op(_as2d(a), _as2d(b)))
        with np.errstate(divide="ignore", invalid="ignore"):
            return op(a, b)

    @staticmethod
    def string(text) -> Str:
        """A ``"…"`` literal."""
        return Str(text)

    def _string_operator(self, name: str, a, b):
        if name != "plus":
            sym = {"minus": "-", "times": ".*", "rdivide": "./",
                   "ldivide": ".\\", "power": ".^", "mtimes": "*",
                   "mrdivide": "/", "mldivide": "\\", "mpower": "^"}[name]
            raise MatlabError(f"Operator '{sym}' is not supported for "
                              f"operands of type 'string'.")
        left, right = _string_pair(a, b)
        grid = [[x + y for x, y in zip(p, q, strict=True)]
                for p, q in zip(left, right, strict=True)]
        if not grid or not grid[0]:
            return StrArray([], rows=len(grid))
        out = StrArray.from_grid(grid)
        return _strarray(out, out.rows)

    def _compare(self, a, b, op, sym="=="):
        if "categorical" in (getattr(a, "ml_class", ""),
                             getattr(b, "ml_class", "")):
            return op(a, b)
        a, b = _one_operand(a), _one_operand(b)
        if isinstance(a, CharMatrix) or isinstance(b, CharMatrix):
            # A char matrix compares element by element, on its codes.
            a, b = _char_operand(a), _char_operand(b)
        strings = isinstance(a, (Str, StrArray)) or isinstance(
            b, (Str, StrArray))      # a string meets text in a cell fine
        for x in (a, b):
            if (isinstance(x, (Cell, Struct, StructArray)) and not strings) or (
                    sym not in ("==", "~=") and _is_function(x)):
                raise MatlabError(
                    f"Operator '{sym}' is not supported for operands of "
                    f"type '{self.lib.f_class(x)}'.")
        if isinstance(a, (Str, StrArray)) or isinstance(b, (Str, StrArray)):
            if getattr(a, "nd", None) is None \
                    and getattr(b, "nd", None) is None \
                    and not (type(a) is Cell or type(b) is Cell):
                left, right = _string_pair(a, b)
                out = np.array([[bool(op(x, y))
                                 for x, y in zip(p, q, strict=True)]
                                for p, q in zip(left, right, strict=True)],
                               dtype=bool)
                return bool(out[0, 0]) if out.size == 1 else (
                    _normalise(out) if out.ndim == 2 else
                    np.zeros((len(left), 0), bool))
            left, right = _string_items(a), _string_items(b)
            if len(left) == 1 and len(right) != 1:
                left = left * len(right)
            elif len(right) == 1 and len(left) != 1:
                right = right * len(left)
            elif len(left) != len(right):
                raise MatlabError("Arrays have incompatible sizes for this "
                                  "operation.")
            out = [bool(op(x, y)) for x, y in zip(left, right, strict=False)]
            if len(out) == 1:
                return out[0]
            big = a if isinstance(a, StrArray) and len(a) == len(out) else b
            if isinstance(big, StrArray) and len(big) == len(out) \
                    and big.nd is None:
                r, c = big.dims
                return _normalise(
                    np.array(out, dtype=bool).reshape((c, r)).T)
            return np.array(out, dtype=bool)
        if _nt.is_int(a) and _nt.is_int(b) and (
                _nt.num_class(a) != _nt.num_class(b)) or (
                _nt.wide(a, b) and all(np.asarray(x).dtype.kind in "iufb"
                                       for x in (a, b))):
            # Relational operators take two integer classes, and compare
            # the values exactly (as Python ints, past double's 2^53).
            try:
                out = op(np.asarray(a).astype(object),
                         np.asarray(b).astype(object))
            except ValueError:
                raise MatlabError("Arrays have incompatible sizes for this "
                                  "operation.") from None
            out = np.asarray(out, dtype=bool)
            return bool(out) if out.ndim == 0 else out
        if _nt.is_typed(a) or _nt.is_typed(b):
            _nt.check_pair(a, b, single=False)
            a, b = _nt.to_double(a), _nt.to_double(b)
        a, b = _coerce(a, b)
        if isinstance(a, str) and isinstance(b, str):
            if len(a) != len(b) and len(a) != 1 and len(b) != 1:
                raise MatlabError("Arrays have incompatible sizes; use "
                                  "strcmp to compare text.")
            a, b = np.array([ord(c) for c in a]), np.array([ord(c) for c in b])
        elif isinstance(a, str) or isinstance(b, str):
            # A char vector against numbers: its character codes.
            a, b = (_char_codes(x) if isinstance(x, str) else x
                    for x in (a, b))
        if sym not in ("==", "~=") and (np.iscomplexobj(a)
                                        or np.iscomplexobj(b)):
            # MATLAB orders complex numbers by their real parts.
            a, b = np.real(a), np.real(b)
        try:
            out = _broadcast_nd(a, b, op) if _is_nd(a) or _is_nd(b) \
                else op(a, b)
        except ValueError as exc:
            if "broadcast" not in str(exc):
                raise
            raise MatlabError("Arrays have incompatible sizes for this "
                              "operation.") from None
        return bool(out) if isinstance(out, (bool, np.bool_)) else out

    @_symbolic_aware("eq")
    def eq(self, a, b):
        if _is_lti(a) and _is_lti(b):
            return lti_equal(a, b)
        if hasattr(a, "_ml_graphic") or hasattr(b, "_ml_graphic"):
            return lib_handles.equal(a, b)
        return self._compare(a, b, lambda x, y: x == y, '==')

    @_symbolic_aware("ne")
    def ne(self, a, b):
        if _is_lti(a) and _is_lti(b):
            return not lti_equal(a, b)
        if hasattr(a, "_ml_graphic") or hasattr(b, "_ml_graphic"):
            return self.logical_not(lib_handles.equal(a, b))
        return self._compare(a, b, lambda x, y: x != y, '~=')

    @_symbolic_aware("lt")
    def lt(self, a, b):
        return self._compare(a, b, lambda x, y: x < y, '<')

    @_symbolic_aware("le")
    def le(self, a, b):
        return self._compare(a, b, lambda x, y: x <= y, '<=')

    @_symbolic_aware("gt")
    def gt(self, a, b):
        return self._compare(a, b, lambda x, y: x > y, '>')

    @_symbolic_aware("ge")
    def ge(self, a, b):
        return self._compare(a, b, lambda x, y: x >= y, '>=')

    @staticmethod
    def logical_and(a, b):
        if _is_sym(a) or _is_sym(b):
            return _symbolic.binary("and", a, b)
        _no_nan(a), _no_nan(b)
        out = np.logical_and(a, b)
        return bool(out) if np.ndim(out) == 0 else out

    @staticmethod
    def logical_or(a, b):
        if _is_sym(a) or _is_sym(b):
            return _symbolic.binary("or", a, b)
        _no_nan(a), _no_nan(b)
        out = np.logical_or(a, b)
        return bool(out) if np.ndim(out) == 0 else out

    @staticmethod
    def logical_not(a):
        if _is_sym(a):
            return _symbolic.negate(a)
        if isinstance(a, (Cell, Struct, StructArray)):
            kind = "struct" if not isinstance(a, Cell) else (
                "string" if isinstance(a, StrArray) else "cell")
            raise MatlabError(f"Operator '~' is not supported for operands "
                              f"of type '{kind}'.")
        _no_nan(a)
        out = np.logical_not(_char_operand(a))      # ~'a' is on its code
        return bool(out) if np.ndim(out) == 0 else out

    def uminus(self, a):
        if isinstance(a, _cls.ClassObject):
            return _cls.overload_unary("uminus", a)
        if isinstance(a, Deferred):
            return -a
        if _nt.is_typed(a):
            if _nt.wide(a):
                return _nt.cast(-np.asarray(a).astype(object), _nt.num_class(a))
            return _nt.cast(-_nt.to_double(a), _nt.num_class(a))
        if isinstance(a, (Str, StrArray, Cell, Struct, StructArray)) \
                or _is_function(a):
            raise MatlabError(f"Operator '-' is not supported for operands "
                              f"of type '{self.lib.f_class(a)}'.")
        a = _bool_to_double(_char_operand(_one_operand(a)))
        if type(a) is int and a == 0:
            return -0.0                  # a double: 1 / -0 is -Inf
        return -a

    @staticmethod
    def uplus(a):
        return a

    @staticmethod
    def transpose(a):
        if isinstance(a, _cls.ClassObject):
            return _cls.overload_unary("transpose", a)
        if _is_sym(a):
            return _symbolic.transpose(a, conjugate=False)
        if isinstance(a, np.ndarray):
            if a.ndim > 2:
                raise MatlabError("Transpose on ND array is not defined. "
                                  "Use PERMUTE instead.")
            if a.ndim == 1:
                return a.reshape(-1, 1)
            if a.ndim == 2 and a.shape[1] == 1:
                return a.reshape(-1) if a.size else a.reshape(1, 0)
            return a.T
        if isinstance(a, (Cell, StructArray)):
            if a.nd is not None:
                raise MatlabError("Transpose on ND array is not defined. "
                                  "Use PERMUTE instead.")
            r, c = a.dims
            out = type(a)((a[i + j * r] for i in range(r)
                           for j in range(c)), rows=c)
            if not len(a) and (r, c) != (0, 0):
                out.empty_dims = (c, r)
            return out
        if type(a) is str and len(a) > 1 or isinstance(a, CharMatrix):
            return _chars.to_chars(_as2d(_chars.to_codes(a)).T)
        if _is_lti(a):
            return _lti_transpose(a, conjugate=False)
        if hasattr(a, "ml_vec") and hasattr(a, "a"):
            return a._new(a.a.T)               # datetimes, handles
        return a

    def ctranspose(self, a):
        if isinstance(a, _cls.ClassObject):
            return _cls.overload_unary("ctranspose", a)
        if _is_sym(a):
            return _symbolic.transpose(a, conjugate=True)
        if _is_lti(a):
            return _lti_transpose(a, conjugate=True)
        out = self.transpose(a)
        if isinstance(out, np.ndarray) and np.iscomplexobj(out):
            return out.conj()
        if isinstance(out, complex):
            return out.conjugate()
        return out

    # ── running a script ────────────────────────────────────────

    def begin(self, folder: str | None = None, *,
              keep_figures: bool = False) -> None:
        """
        Start a run. A script's starts with no figures; a line typed at the
        prompt keeps the last one's, so that it can amend them.
        """
        if not keep_figures:
            self.figures = Figures()
        self.script_folder = folder
        self._cwd = None
        self._listing.clear()
        from . import api
        api.function_file_finder = self.find_file     # help of a user file

    def clear(self, names: tuple[str, ...]) -> None:
        """
        ``clear`` and ``clear variables`` empty the workspace and leave the
        globals' values; ``clear global`` removes globals everywhere;
        ``clear functions`` forgets function files and so their
        persistents; ``clear all`` does all three.
        """
        keep = self.script_functions
        word = names[0].lower().lstrip("-") if names else ""
        if word in ("all", "functions"):
            self._forget_functions()
        if word in ("all", "global"):
            gone = self._clear_targets(names[1:]) if word == "global" \
                and names[1:] else list(self.global_vars)
            for name in gone:
                self.global_vars.pop(name, None)
            if word == "global":
                shown = [n for n in gone if n in self._workspace_globals]
                self._workspace_globals.difference_update(gone)
                if self._clear is not None and shown:
                    self._clear(*shown)
                return
            self._workspace_globals.clear()
        if word == "functions" or self._clear is None:
            return
        if names and word not in ("all", "variables"):
            named = self._clear_targets(names)
            self._forget_named_functions(
                [n for n in named if _ns_key(n) not in self.ns])
            targets = [n for n in named if n not in keep]
            if not targets:         # ``clear fname``: no variable to remove
                return
            # The global keeps its value; the workspace loses its link.
            self._workspace_globals.difference_update(targets)
            self._clear(*targets)
            return
        self._workspace_globals.clear()
        saved = {n: self.ns[n] for n in keep if n in self.ns}
        self._clear()
        self.ns.update(saved)

    def clear_in_function(self, args: tuple) -> Callable[[str], bool]:
        """
        ``clear`` inside a function. It never touches the base workspace:
        the function's own variables are Python locals, which the
        translated code deletes itself, asking the predicate returned here
        which of them this ``clear`` names. ``clear all``, ``clear
        functions`` and ``clear global`` keep their effects beyond the
        function, as in MATLAB.
        """
        names = [str(a) for a in args if isinstance(a, str)]
        word = names[0].lower().lstrip("-") if names else ""
        if word in ("all", "functions"):
            self._forget_functions()
        if word in ("all", "global"):
            gone = (self._clear_targets(tuple(names[1:]))
                    if word == "global" and names[1:]
                    else list(self.global_vars))
            for name in gone:
                self.global_vars.pop(name, None)
        if word == "functions":
            return lambda name: False
        if not names or word in ("all", "variables") or (
                word == "global" and not names[1:]):
            return lambda name: True
        if word == "global":
            names = names[1:]
        patterns, regexps, keep = [], [], []
        mode = "plain"
        for n in names:
            low = n.lower()
            if low == "-regexp":
                mode = "regexp"
            elif low == "-except":
                mode = "except"
            elif mode == "regexp":
                regexps.append(n)
            elif mode == "except":
                keep.append(n)
            else:
                patterns.append(n)
        everything = not patterns and not regexps

        def covers(name: str) -> bool:
            if any(fnmatch.fnmatchcase(name, k) for k in keep):
                return False
            return everything or any(
                fnmatch.fnmatchcase(name, p) for p in patterns) or any(
                re.search(r, name) for r in regexps)

        return covers

    def _forget_functions(self) -> None:
        """Drop loaded function files, and empty every persistent store."""
        functions = [entry[1] for entry in self._files.values()]
        functions += [self.ns.get(n) for n in self.script_functions]
        for fn in functions:
            for default in getattr(fn, "__defaults__", None) or ():
                if isinstance(default, dict):
                    default.clear()
        self._files.clear()

    def _forget_named_functions(self, names: list[str]) -> None:
        """``clear cnt`` of a function file: it is loaded afresh, so its
        persistent variables start empty."""
        for path in list(self._files):
            if os.path.splitext(os.path.basename(path))[0] in names:
                for default in getattr(self._files[path][1], "__defaults__",
                                       None) or ():
                    if isinstance(default, dict):
                        default.clear()
                del self._files[path]

    def _clear_targets(self, names: tuple[str, ...]) -> list[str]:
        """
        The variables ``clear`` names: ``K*`` by wildcard, and every name
        after ``-regexp`` by regular expression. Taken literally, both
        matched no variable and removed nothing without a word.
        """
        user = [user_name(n) for n, v in self.ns.items()
                if not n.startswith("_")
                and not isinstance(v, types.ModuleType)
                and v is not self.base.get(n, object())]
        lowered = [n.lower() for n in names]
        if "-except" in lowered:
            # ``clear -except a b*``: everything (or what is named before
            # it) but these.
            at = lowered.index("-except")
            kept = set(self._clear_targets(tuple(names[at + 1:])))
            gone = self._clear_targets(tuple(names[:at])) if at else user
            return [n for n in gone if n not in kept]
        targets, regexp = [], False
        for name in names:
            if name.lower() == "-regexp":
                regexp = True
            elif regexp:
                targets += [u for u in user if re.search(name, u)]
            elif any(c in name for c in "*?["):
                targets += [u for u in user if fnmatch.fnmatchcase(u, name)]
            else:
                targets.append(name)
        return targets

    def workspace(self) -> dict[str, Any]:
        """The script's variables, as ``save`` and ``whos`` see them."""
        return {
            user_name(name): value for name, value in self.ns.items()
            if not name.startswith("_")
            and value is not self.base.get(name, object())
            and (value is None or _is_number(value) or isinstance(
                value, (str, np.ndarray, Struct, StructArray, Cell,
                        CharMatrix)))
        }


class _Unbound:
    """What an anonymous function captured for a name with no value."""

    def __repr__(self) -> str:
        return "<unbound>"


_UNBOUND = _Unbound()


def _ns_key(name: str) -> str:
    """The Python name a MATLAB variable lives under in a namespace."""
    from .matlab import _py_name
    return _py_name(name)


def user_name(key: str) -> str:
    """The MATLAB name of a namespace key (``str_`` is the variable ``str``)."""
    from .matlab import _PY_RESERVED
    if key.endswith("_") and key[:-1] in _PY_RESERVED:
        return key[:-1]
    return key


def _remap_cells(name: str, x, fn):
    """
    A cell or struct array rearranged the way ``fn`` rearranges an array of
    positions: ``circshift``, ``repmat``, ``sort`` and the flips of a cell
    give the numeric function the position of each element, then pick the
    elements by the positions it comes back with. An empty result keeps its
    size (``repmat(cell(2, 0), 2, 3)`` is 4×0).
    """
    dims = _dims_of(x)
    pos = np.arange(math.prod(dims), dtype=float).reshape(dims, order="F")
    out = np.asarray(fn(pos))
    if out.ndim == 0:
        out = out.reshape(1, 1)
    elif out.ndim == 1:
        out = out.reshape(1, -1)
    shape = tuple(out.shape)
    while len(shape) > 2 and shape[-1] == 1:
        shape = shape[:-1]
    items = [x[int(p)] for p in out.reshape(-1, order="F")]
    if isinstance(x, StrArray):
        return _strarray(items, out.shape[0]) if items else StrArray()
    result = type(x)(items, rows=shape[0])
    if len(shape) > 2:
        result.nd = shape
    elif not items and shape != (0, 0):
        result.empty_dims = shape
    return result


def _to_grid(x) -> np.ndarray:
    """A cell or struct array as an object array of its full shape."""
    flat = np.empty(len(x), dtype=object)
    for i, v in enumerate(x):
        flat[i] = v
    return flat.reshape(_dims_of(x), order="F")


def _from_grid(proto, grid: np.ndarray):
    """The cell or struct array (like ``proto``) an object array holds."""
    shape = tuple(grid.shape)
    while len(shape) > 2 and shape[-1] == 1:
        shape = shape[:-1]
    flat = grid.reshape(shape, order="F").reshape(-1, order="F")
    out = type(proto)(list(flat), rows=shape[0])
    out.nd = shape if len(shape) > 2 else None
    if not len(out) and len(shape) == 2 and shape != (0, 0):
        out.empty_dims = shape
    return out


def _join_grids(grids: list, axis: int):
    """``np.concatenate`` of object grids along ``axis``, padding trailing
    dimensions with 1 and giving MATLAB's message for a mismatch."""
    n = max(g.ndim for g in grids)
    grids = [g.reshape(g.shape + (1,) * (n - g.ndim)) for g in grids]
    try:
        return np.concatenate(grids, axis=axis)
    except ValueError:
        raise MatlabError("Dimensions of arrays being concatenated are "
                          "not consistent.") from None


def _concat_nd_cells(rows: list[list]) -> Cell:
    """``[a, b; c, d]`` where a cell has three or more dimensions: the
    pieces join along dimension 2 within a row, then along 1 down the rows."""
    stacked = []
    for row in rows:
        parts = []
        for x in row:
            if isinstance(x, Cell):
                if x.nd is None and not x and x.dims == (0, 0):
                    continue                        # a 0×0 cell is nothing
                parts.append(_to_grid(x))
            elif isinstance(x, np.ndarray) and x.shape == (0, 0):
                continue                            # [c, []] is c
            else:
                one = np.empty((1, 1), dtype=object)
                one[0, 0] = x
                parts.append(one)
        if parts:
            stacked.append(_join_grids(parts, 1))
    if not stacked:
        return Cell()
    return _from_grid(Cell(), _join_grids(stacked, 0))


def _cat_cells(dim: int, parts) -> Cell:
    """``cat(dim, c1, c2, …)`` for cells, along a dimension from the third."""
    cells = [p for p in parts if not (isinstance(p, np.ndarray)
                                      and p.size == 0)]
    cells = [StructArray([c]) if isinstance(c, Struct) else c for c in cells]
    kind = StructArray if isinstance(cells[0], StructArray) else Cell
    if not all(type(c) is kind or (kind is Cell and isinstance(c, Cell))
               for c in cells):
        raise MatlabError("Concatenation of a cell array with another "
                          "type is not supported.")
    sizes = [_dims_of(c) + (1,) * (dim - len(_dims_of(c))) for c in cells]
    if any(len(d) > dim for d in sizes) or \
            len({d[:dim - 1] for d in sizes}) > 1:
        raise MatlabError("Dimensions of arrays being concatenated are "
                          "not consistent.")
    # Joining along the last dimension just appends, column-major.
    out = kind((v for c in cells for v in c), rows=sizes[0][0])
    shape = sizes[0][:dim - 1] + (sum(d[dim - 1] for d in sizes),)
    while len(shape) > 2 and shape[-1] == 1:
        shape = shape[:-1]
    out.nd = shape if len(shape) > 2 else None
    return out


def _is_nd(x) -> bool:
    return isinstance(x, np.ndarray) and x.ndim > 2


def _fold_dims(dims: tuple, k: int) -> tuple:
    """``dims`` as seen by ``k`` subscripts: the last stands for the rest."""
    if k >= len(dims):
        return tuple(dims) + (1,) * (k - len(dims))
    return tuple(dims[:k - 1]) + (math.prod(dims[k - 1:]),)


def _fold(a: np.ndarray, k: int) -> np.ndarray:
    """``a`` reshaped for ``k`` subscripts (column-major, as MATLAB does)."""
    base = a if a.ndim > 2 else _as2d(a)
    dims = _fold_dims(base.shape, k)
    return base if dims == base.shape else base.reshape(dims, order="F")


def _linear_result_shape(a: np.ndarray, arg, k: int) -> tuple[int, int]:
    """
    The shape of ``a(arg)`` with one subscript (MathWorks, "Array
    indexing"): a vector indexed by a vector keeps its own orientation;
    otherwise the result has the shape of the index, and a logical mask
    gives what ``find(mask)`` gives (a row for a row mask, else a column).
    """
    ra = np.asarray(arg)
    if ra.dtype == bool:
        row = ra.ndim <= 1 or (ra.ndim == 2 and ra.shape[0] == 1)
        shape = (1, k) if row else (k, 1)
        index_is_vector = ra.ndim <= 1 or (ra.ndim == 2 and 1 in ra.shape)
    else:
        if ra.ndim == 2 and ra.shape == (0, 0):
            return (0, 0)
        if ra.ndim <= 1:
            shape = (1, k)
        elif ra.ndim == 2:
            shape = ra.shape
        else:
            shape = (k, 1)
        index_is_vector = ra.ndim <= 1 or (ra.ndim == 2 and 1 in ra.shape)
    vector = a.size > 1 and (a.ndim == 1 or (a.ndim == 2 and 1 in a.shape))
    if vector and index_is_vector:
        return (1, k) if (a.ndim == 1 or a.shape[0] == 1) else (k, 1)
    return shape


def _linear_positions(dims: tuple, idx: list) -> list[int]:
    """Column-major offsets of the elements at ``idx[i]`` along ``dims[i]``."""
    out = [0]
    stride = 1
    for ids, d in zip(idx, dims, strict=False):
        out = [o + int(i) * stride for i in ids for o in out]
        stride *= d
    return out


def _broadcast_nd(a, b, op):
    """``op(a, b)`` with MATLAB's implicit expansion, for N-D operands."""
    if not (isinstance(a, np.ndarray) and isinstance(b, np.ndarray)):
        with np.errstate(divide="ignore", invalid="ignore"):
            return _nd(np.asarray(op(a, b)))
    n = max(a.ndim, b.ndim, 2)
    A, B = _padded(a, n), _padded(b, n)
    if not all(x == y or x == 1 or y == 1 for x, y in zip(A.shape, B.shape, strict=False)):
        raise MatlabError(
            f"Arrays have incompatible sizes for this operation: "
            f"{_size_text(_dims_of(a))} and {_size_text(_dims_of(b))}.")
    with np.errstate(divide="ignore", invalid="ignore"):
        return _nd(np.asarray(op(A, B)))


def _normalise_row(a: np.ndarray, was_row: bool):
    if was_row and a.ndim == 2 and a.shape[0] == 1 and a.shape[1]:
        return a.reshape(-1)
    return a


def _objective_value(out) -> float:
    """What ``fzero`` and ``fminsearch`` read from a call of the function."""
    if _numel(out) != 1:
        raise MatlabError("The function must return a scalar value; it "
                          f"returned {_numel(out)} values.")
    return float(np.real(_scalar_of(out)))


def _scalar_of(x):
    if isinstance(x, np.ndarray):
        if x.size == 0:
            raise MatlabError("The colon operator needs non-empty bounds.")
        x = x.reshape(-1)[0]
    if isinstance(x, np.generic):
        x = x.item()
    return x


def _size_values(x) -> list[int]:
    """
    One size argument of ``zeros`` and the like as whole numbers: a number,
    or a row or column of them (``zeros([1;2;3])`` is 1×2×3). An empty
    argument gives no sizes. MATLAB's messages for anything else.
    """
    if isinstance(x, (bool, int, float, complex, np.number, np.bool_)):
        a = np.array([x])
    elif isinstance(x, np.ndarray):
        a = x
    else:
        raise MatlabError("Size inputs must be numeric.",
                          "MATLAB:NonNumericInput")
    if a.dtype.kind not in "biufc":
        raise MatlabError("Size inputs must be numeric.",
                          "MATLAB:NonNumericInput")
    if a.size == 0:
        return []
    if a.ndim > 1 and sum(n != 1 for n in a.shape) > 1:
        raise MatlabError("Size vector should be a row vector with real "
                          "elements.", "MATLAB:checkDimCommon:nonRowVector")
    a = a.reshape(-1)
    if a.dtype.kind == "c":
        if np.any(a.imag):
            raise MatlabError("Size inputs must be integers.",
                              "MATLAB:NonIntegerInput")
        a = a.real
    if a.dtype.kind == "f" and not np.all(np.isfinite(a) & (a == np.round(a))):
        raise MatlabError("Size inputs must be integers.",
                          "MATLAB:NonIntegerInput")
    return [int(v) for v in a]


_DIM_ERROR = "Dimension argument must be a positive integer scalar within " \
             "indexing range."
_DIMS_ERROR = "Dimension argument must be a positive integer scalar, a " \
              "vector of unique positive integers, or 'all'."


def dim_arg(dim, *, all_ok: bool = False, vector_ok: bool = False):
    """
    MATLAB's ``dim`` argument: a positive whole number, given back as an
    ``int`` (1-based). Where the function allows them, ``'all'`` (given
    back as ``"all"``) and a vector of distinct dimensions (a sorted tuple).
    Anything else is MATLAB's error.
    """
    many = all_ok or vector_ok
    message = _DIMS_ERROR if many else _DIM_ERROR
    ident = "MATLAB:getdimarg:dimensionMustBePositiveInteger"
    if isinstance(dim, str):
        if all_ok and dim.lower() == "all":
            return "all"
        raise MatlabError(message, ident)
    if isinstance(dim, (bool, int, float, np.number, np.bool_)):
        a = np.array([dim])
    elif isinstance(dim, np.ndarray):
        a = dim.reshape(-1)
    else:
        raise MatlabError(message, ident)
    if (a.dtype.kind not in "biuf" or a.size == 0
            or (a.size > 1 and not vector_ok)):
        raise MatlabError(message, ident)
    a = a.astype(float)
    if not np.all(np.isfinite(a) & (a >= 1) & (a == np.round(a))):
        raise MatlabError(message, ident)
    if a.size > 1:
        if len(set(a.tolist())) != a.size:
            raise MatlabError(message, ident)
        return tuple(sorted(int(v) for v in a))
    return int(a[0])


def _basic_solution(A, B):
    """
    ``A\\B`` for a matrix that is not square: the least-squares solution with
    at most ``rank(A)`` non-zeros (a pivoted QR), as MATLAB's mldivide gives,
    not the minimum-norm one (that is ``pinv(A)*B`` or ``lsqminnorm``).
    """
    import scipy.linalg
    m, n = A.shape
    Q, R, piv = scipy.linalg.qr(A, mode="economic", pivoting=True)
    d = np.abs(np.diag(R))
    if not d.size or d[0] == 0:
        return np.zeros((n, B.shape[1]), dtype=np.result_type(A, B, float))
    rank = int(np.sum(d > max(m, n) * np.finfo(float).eps * d[0]))
    c = Q[:, :rank].conj().T @ B
    xb = scipy.linalg.solve_triangular(R[:rank, :rank], c)
    x = np.zeros((n, B.shape[1]), dtype=xb.dtype)
    x[piv[:rank], :] = xb
    # Rounding noise in a component that is exactly zero (MATLAB shows 0).
    top = np.abs(x).max(axis=0, keepdims=True)
    x[np.abs(x) < 64 * np.finfo(float).eps * top] = 0
    return x


#: Numeric functions that read a char matrix as its character codes.
_CHAR_AS_NUMBERS = frozenset("""
abs floor ceil round fix mod rem sign sqrt exp log log2 log10 sin cos tan
sum prod cumsum cumprod max min mean median diff real imag conj double
""".split())


def _concat_maps(rows):
    """``[m; n]``: a new map holding the keys of both (the later wins)."""
    maps = [x for row in rows for x in row]
    if not all(isinstance(m, MapObject) for m in maps) or any(
            len(r) != 1 for r in rows):
        raise MatlabError("Only vertical concatenation of containers.Map "
                          "objects is supported.")
    first = maps[0]
    if any(m.key_type != first.key_type for m in maps):
        raise MatlabError("Cannot concatenate maps with different key "
                          "types.")
    types = {m.value_type for m in maps}
    out = MapObject(first.key_type, first.value_type if len(types) == 1
                    else "any")
    for m in maps:
        out.data.update(m.data)
    return out


def _bool_to_double(x):
    """A logical array as doubles (arithmetic never returns logical)."""
    if isinstance(x, np.ndarray) and x.dtype == bool:
        return x.astype(float)
    return x


def _coerce(a, b):
    """A one-element array meeting a system becomes a plain number."""
    def unbox(x):
        if isinstance(x, np.ndarray) and x.size == 1:
            return x.reshape(-1)[0].item()
        if isinstance(x, (bool, np.bool_)):
            return int(x)
        return x
    if _is_lti(a) or _is_lti(b):
        return unbox(a), unbox(b)
    if isinstance(a, np.ndarray) and a.size == 1 and not isinstance(
            b, np.ndarray):
        a = a.reshape(-1)[0].item()
    if isinstance(b, np.ndarray) and b.size == 1 and not isinstance(
            a, np.ndarray):
        b = b.reshape(-1)[0].item()
    return a, b


def _divide(a, b):
    if _is_number(a) and _is_number(b):
        try:
            return a / b
        except ZeroDivisionError:
            with np.errstate(divide="ignore", invalid="ignore"):
                zero = math.copysign(0.0, float(np.real(b)))
                return float(np.true_divide(float(np.real(a)), zero))
    with np.errstate(divide="ignore", invalid="ignore"):
        return a / b


def _power(a, b):
    if _is_lti(a):
        return a ** int(b)
    if _is_number(a) and _is_number(b):
        if type(a) is int and type(b) is int and b > 0 and abs(a) > 1 \
                and b * math.log2(abs(a)) > 1025:
            return math.inf if a > 0 or b % 2 == 0 else -math.inf
        try:
            out = _nt.whole(a ** b)
        except ZeroDivisionError:
            return math.inf
        except OverflowError:
            pass    # numpy below gives ±Inf, as MATLAB does
        else:
            return out
    a_arr = np.asarray(a)
    b_arr = np.asarray(b)
    if a_arr.dtype.kind in "iub":
        a_arr = a_arr.astype(float)
    if np.any(np.real(a_arr) < 0) and np.any(b_arr != np.round(b_arr)):
        a_arr = a_arr.astype(complex)
    with np.errstate(divide="ignore", invalid="ignore", over="ignore"):
        return np.power(a_arr, b_arr)


# Library functions that neither keep their arguments nor read the workspace,
# so a call to one leaves the arrays written in place as they are (see
# _OWNED). Anything not listed forgets them all, which is always safe.
_KEEPS_NOTHING = frozenset("""
    numel length size isempty ndims isrow iscolumn isvector isscalar
    isnumeric islogical isreal isfloat isinteger ischar iscell isstruct
    class isa isequal nnz any all isnan isinf isfinite
    abs sqrt exp log log2 log10 sin cos tan asin acos atan atan2 sinh cosh
    tanh floor ceil round fix mod rem sign hypot real imag conj angle
    max min sum prod mean cumsum cumprod norm dot
    zeros ones eye rand randn randi linspace
    double single int8 int16 int32 int64 uint8 uint16 uint32 uint64 logical
    num2str int2str mat2str sprintf fprintf disp
    reshape fliplr flipud flip circshift repmat sort find cummax cummin diff
    var std median mode range histc unique ismember setdiff union intersect
    trace det inv rank polyval polyfit conv interp1 cross kron trapz cumtrapz
    sub2ind ind2sub isspace isletter isdigit strcmp strcmpi nnz fix
    floor ceil triu tril diag cat horzcat vertcat numel cumsum isequal
""".split())

#: Text functions that give a string back when they are given one.
_STRING_KEEP = frozenset("""
upper lower strtrim strrep strcat regexprep replace pad deblank erase
extractBefore extractAfter strip insert join split strsplit fliplr flipud
reverse extractBetween replaceBetween eraseBetween insertAfter insertBefore
""".split())


#: Numeric functions and how many leading arguments are their data. A char
#: argument there is its character codes (``sum('abc')`` is 294); a string,
#: cell, struct or function handle is MATLAB's "Undefined function" error.
_DATA_ARGS = {
    **dict.fromkeys("""sum cumsum cumprod prod mean median trace diff
        poly""".split(), 1),
    **dict.fromkeys("max min trapz cumtrapz kron polyval".split(), 2),
}
#: The same for functions that refuse char too, as MATLAB's linear algebra
#: and signal functions do (``det('ab')`` is an error, not a determinant).
_DATA_NO_TEXT = {
    **dict.fromkeys("""std det inv rank eig xcorr periodogram norm decimate
        spectrogram bitcmp""".split(), 1),
    **dict.fromkeys("conv deconv freqz bitand bitor bitxor bitshift".split(),
                    2),
}


_NAN_WORDS = ("omitnan", "includenan", "omitmissing", "includemissing")


def _deleted(a: np.ndarray, idx, axis: int | None = None) -> np.ndarray:
    """``a`` without the elements, rows or columns ``idx`` (``x(k) = []``)."""
    try:
        return np.delete(a, idx, axis=axis)
    except IndexError:
        raise MatlabError("Cannot delete: the index is past the end of the array.") from None


def _data_args(lib, name: str, args: tuple) -> tuple:
    """The data arguments of a numeric function (see :data:`_DATA_ARGS`)."""
    count = _DATA_ARGS.get(name)
    text = count is not None
    if count is None:
        count = _DATA_NO_TEXT[name]
    out = list(args)
    for k in range(min(count, len(out))):
        a = out[k]
        if (k == 1 and name in ("max", "min") and type(a) is str
                and a.lower() in _NAN_WORDS):
            # ``max(A, 'omitnan')``: the flag only exists after the empty
            # second argument, ``max(A, [], 'omitnan')``; never char codes.
            raise MatlabError(
                f"Invalid data type. Second argument must be numeric or "
                f"logical. To use '{a}', write {name}(A, [], '{a}').",
                "MATLAB:max:invalidDataType")
        if text and (type(a) is str or isinstance(a, CharMatrix)):
            out[k] = _char_operand(a)
        elif isinstance(a, (str, Str, StrArray, Cell, Struct, StructArray,
                            CharMatrix)) or _is_function(a):
            raise MatlabError(
                f"Undefined function '{name}' for input arguments of type "
                f"'{lib.f_class(a)}'.", "MATLAB:UndefinedFunction")
    return tuple(out)


def _restring(result):
    """A text function's char (or cell of char) result, as strings."""
    if type(result) is str:
        return Str(result)
    if type(result) is Cell and result and all(
            isinstance(v, str) for v in result):
        return _strarray(result, result.rows)
    return result


def _string_items(x) -> list[str]:
    """The text of each element of a string operand (or of a number)."""
    if isinstance(x, StrArray):
        return list(x)
    if isinstance(x, str):
        return [x if isinstance(x, Missing) else str(x)]
    if _is_number(x) or isinstance(x, np.ndarray):
        # Five significant digits, as ``string`` and ``num2str`` write a
        # number, whatever ``format`` is set: "f = " + 0.1 is "f = 0.1".
        return [_string_number(v) for v in np.asarray(x).reshape(-1)]
    raise MatlabError(f"Operator is not supported for operands of type "
                      f"'{type(x).__name__}' and 'string'.")


def _string_table(x) -> list[list[str]]:
    """The text of each element of a string operand, row by row."""
    if isinstance(x, StrArray):
        return x.grid()
    if isinstance(x, CharMatrix):
        return [[row] for row in x.rows]
    if isinstance(x, np.ndarray) and x.ndim == 2:
        return [[_string_number(v) for v in row] for row in x]
    return [_string_items(x)]


def _string_pair(a, b) -> tuple[list[list[str]], list[list[str]]]:
    """Both operands of ``+`` on strings, a single row or column repeated to
    the other's size."""
    p, q = _string_table(a), _string_table(b)
    sizes = [(len(g), len(g[0]) if g else 0) for g in (p, q)]
    for (m, n), (k, w) in (sizes, sizes[::-1]):
        if (m != k and 1 not in (m, k)) or (n != w and 1 not in (n, w)):
            raise MatlabError("Arrays have incompatible sizes for this "
                              "operation.")
    rows = sizes[1][0] if sizes[0][0] == 1 else sizes[0][0]
    cols = sizes[1][1] if sizes[0][1] == 1 else sizes[0][1]

    def spread(g):
        g = [r * cols if len(r) == 1 else r for r in g]
        return g * rows if len(g) == 1 else g
    return spread(p), spread(q)


def _string_number(v) -> str:
    """One number as text joined to a string."""
    if isinstance(v, (bool, np.bool_)):
        return "true" if v else "false"
    if isinstance(v, np.integer):
        return str(int(v))
    return _num2str(v, None)


def _string_grid(x) -> list[list]:
    if isinstance(x, StrArray):
        return x.grid()
    return [[t if isinstance(t, Missing) else Str(t)
             for t in _string_items(x)]]


def _as_text(x) -> str:
    if isinstance(x, str):
        return x
    if isinstance(x, np.ndarray):
        return "".join(chr(int(v)) for v in x.reshape(-1))
    if _is_number(x):
        return chr(int(x))
    return str(x)


_NUMERIC_CLASSES = ("double", "single") + _nt.INT_NAMES

#: An error identifier: ``component:mnemonic``, one or more colons.
_IDENTIFIER = re.compile(r"^[A-Za-z][\w-]*(:[\w-]+)+$")


def _lib_attr(name: str) -> str:
    return f"f_{name}"


# ──────────────────────────────────────────────────────────────
#  The MATLAB library
# ──────────────────────────────────────────────────────────────

def _nargout(fn):
    fn._ml_nargout = True
    fn._ml_function = True
    return fn


def _restring_like(result, *inputs):
    """
    A set function's or reshape's answer in the class of its inputs: text
    from a string (array) comes back a string (array), not a cell.
    """
    if not any(isinstance(i, (Str, StrArray)) for i in inputs):
        return result

    def conv(v):
        if isinstance(v, Cell) and not isinstance(v, StrArray) \
                and v.nd is None and all(isinstance(e, str) for e in v):
            return _strarray(v, v.rows) if len(v) else StrArray(
                v, rows=v.rows)
        return v

    if isinstance(result, tuple):
        return (conv(result[0]), *result[1:])
    return conv(result)


def _named(fn):
    fn._ml_names = True
    return fn


def _is_linespec(x) -> bool:
    """
    A line specification: at most one line style, one colour letter and one
    marker, in any order — ``'r--o'``, ``'o-r'``, ``':'``, ``'x'``.
    """
    if not isinstance(x, str) or not x or len(x) > 4:
        return False
    rest = x
    for style in ("--", "-.", "-", ":"):
        if style in rest:
            rest = rest.replace(style, "", 1)
            break
    colours = sum(c in "rgbcmykw" for c in rest)
    markers = sum(c in ".o+*xsd^v<>ph" for c in rest)
    return colours <= 1 and markers <= 1 and colours + markers == len(rest)


# The everyday-data functions live in modules of their own, one mixin each;
# a method defined here wins over a mixin's of the same name.
from . import classes as _cls  # noqa: E402
from . import lib_handles  # noqa: E402
from .lib_args import ArgumentLibrary  # noqa: E402
from .lib_categorical import CategoricalLibrary  # noqa: E402
from .lib_cells import CellLibrary  # noqa: E402
from .lib_classes import ClassLibrary  # noqa: E402
from .lib_common import CommonLibrary  # noqa: E402
from .lib_compat import CompatLibrary  # noqa: E402
from .lib_control import ControlLibrary  # noqa: E402
from .lib_dates import (  # noqa: E402
    CalDuration,
    DateLibrary,
    Datetime,
    Duration,
    time_colon,
)
from .lib_files import FileLibrary  # noqa: E402
from .lib_handles import HandleLibrary  # noqa: E402
from .lib_lang import LanguageLibrary  # noqa: E402
from .lib_maths import MathLibrary, add_distributions  # noqa: E402
from .lib_optim import OptimLibrary  # noqa: E402
from .lib_plot import PlotLibrary  # noqa: E402
from .lib_plot_more import MorePlotLibrary  # noqa: E402
from .lib_signal import SignalLibrary  # noqa: E402
from .lib_sim import SimulinkLibrary  # noqa: E402
from .lib_stats import StatsLibrary  # noqa: E402
from .lib_strings import StringLibrary  # noqa: E402
from .lib_system import SystemLibrary  # noqa: E402
from .lib_tables import (  # noqa: E402,E501
    TableLibrary,
    concat_objects,
    install_dispatch,
)
from .lib_text import TextLibrary  # noqa: E402
from .lib_types import TypesLibrary  # noqa: E402


def _by_parts(fn):
    """``floor``, ``ceil`` and ``fix`` of a complex number: each part."""
    def parts(x):
        if np.iscomplexobj(x):
            return fn(np.real(x)) + 1j * fn(np.imag(x))
        return fn(x)
    return parts


def _elementwise_verdict(validator, value) -> bool:
    """
    Whether a validator answers a text value one character at a time, as
    ``@(x) x > 0`` does: that text is a parameter name, not the value.
    """
    try:
        ok = validator(value)
    except Exception:            # noqa: BLE001 — _check reports it
        return False
    return isinstance(ok, np.ndarray) and ok.size != 1


def _char_codes(text: str):
    """A char vector as its character codes: a number for one character."""
    codes = [float(ord(c)) for c in text]
    return codes[0] if len(codes) == 1 else np.array(codes)


def _lti_norm(sys, p) -> float:
    """``norm(sys)``, ``norm(sys, 2)`` and ``norm(sys, Inf)``: the H2 and
    H-infinity norms, infinite for an unstable model."""
    if isinstance(p, str):
        p = math.inf if p.lower() == "inf" else p
    elif not isinstance(p, (int, float)) and np.size(p) == 1:
        p = float(np.asarray(p).reshape(-1)[0])
    if p != 2 and p != math.inf:
        raise MatlabError("The second input of the \"norm\" command must be "
                          "2 or Inf.")
    sys = api._realised(sys)
    poles = np.asarray(ctl.poles(sys))
    unstable = (np.any(np.abs(poles) >= 1 - 1e-12) if sys.isdtime()
                else np.any(poles.real >= -1e-12 * min(
                    1.0, np.abs(poles).max(initial=0.0))))
    if unstable:
        return math.inf
    import warnings
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        small, pace, gain, _ = own_units(to_ss_response(sys))
        if p == 2:
            return float(ctl.norm(small, 2)) * gain * math.sqrt(pace)
        seen = response_peak(small)
        if small.nstates and ctl.isdtime(small, strict=True):
            small = as_continuous(small)
        return max(float(ctl.norm(_square_model(small), "inf")), seen) * gain


def _square_model(sys):
    """``sys`` with zero inputs or outputs added until it has as many of one
    as of the other. The peak gain stays the same, and python-control's is
    only right for square models."""
    p, m = sys.noutputs, sys.ninputs
    if p == m:
        return sys
    k, n = max(p, m), sys.nstates
    b, c, d = np.zeros((n, k)), np.zeros((k, n)), np.zeros((k, k))
    b[:, :m], c[:p], d[:p, :m] = sys.B, sys.C, sys.D
    return ctl.StateSpace(sys.A, b, c, d, sys.dt)


def _lti_inverse(sys):
    """``inv(sys)``: the model of the inverse system. A transfer function
    (or zero-pole-gain model) with one input and output swaps its numerator
    and denominator; the rest go through state space, which needs an
    invertible ``D`` (MATLAB's own condition)."""
    if sys.ninputs != sys.noutputs:
        raise MatlabError("Model must have the same number of inputs and "
                          "outputs.")
    if isinstance(sys, ctl.TransferFunction) and sys.ninputs == 1:
        return 1 / sys
    if isinstance(sys, ctl.TransferFunction):
        from ..core.interconnect import inverse
        try:
            return inverse(sys)
        except ValueError as exc:
            raise MatlabError(f"inv: {exc}") from None
    ss = sys
    d = np.asarray(ss.D, dtype=float)
    if np.linalg.matrix_rank(d) < d.shape[0]:
        raise MatlabError("The D matrix of the model must be invertible "
                          "to compute its inverse.")
    di = np.linalg.inv(d)
    a, b, c = (np.asarray(m, dtype=float) for m in (ss.A, ss.B, ss.C))
    out = ctl.StateSpace(a - b @ di @ c, b @ di, -di @ c, di, ss.dt)
    return out


def _text_to_double(x):
    """One value of ``str2double``: text read as a real or complex number,
    with commas as thousands separators; ``NaN`` for anything else."""
    if not isinstance(x, str):
        return math.nan
    t = x.strip().replace(",", "")
    if not t or "_" in t or re.search(r"[\w.]\s+(?![ij]$)[\w.]", t):
        return math.nan                     # '1 2' is two numbers, not 12
    try:
        return float(t)
    except ValueError:
        pass
    try:
        z = complex(t.replace(" ", "").replace("i", "j")
                    .replace("Jnf", "inf").replace("jnf", "inf"))
    except ValueError:
        return math.nan
    return z.real if z.imag == 0 else z


def _one_operand(x):
    """An operand that is a comma-separated list (``s.a`` of a struct
    array, ``c{:}``) passes its values to the operator as arguments, so
    none is too few and two are too many."""
    if type(x) is not tuple:
        return x
    if not x:
        raise MatlabError("Not enough input arguments.")
    if len(x) > 1:
        raise MatlabError("Too many input arguments.")
    return x[0]


def _char_operand(x):
    """A char vector or matrix as an operand of arithmetic: its codes."""
    if type(x) is str:
        return _char_codes(x) if x else np.zeros((0, 0))
    if isinstance(x, CharMatrix):
        return x.codes()
    return x


def _sign(x):
    """``sign``: a logical is a number here (``sign(true)`` is 1)."""
    a = np.asarray(x)
    return np.sign(a.astype(float) if a.dtype == bool else x)


def _angle(z):
    """``angle(z)``: one input, unlike numpy's (whose second is degrees)."""
    return np.angle(z)


def _real_only(name: str, a, b):
    """``a``, after checking neither of ``mod``/``rem``'s arguments is complex."""
    if np.iscomplexobj(a) or np.iscomplexobj(b):
        raise MatlabError(f"{name}: Invalid data type. Argument must be "
                          f"real.", "Evans:invalidInputType")
    return a


def _asin(x):
    """``asin``: past [-1, 1] the answer is complex, ``asin(2)`` is
    ``1.5708 - 1.3170i`` (numpy gives NaN)."""
    a = np.asarray(x)
    if np.iscomplexobj(a):
        return np.arcsin(a)
    a = a.astype(float)
    out = np.arcsin(np.where(np.abs(a) > 1, np.nan, a))
    far = np.abs(a) > 1
    if not far.any():
        return out
    return np.where(far, np.sign(a) * (math.pi / 2
                                       - 1j * np.arccosh(np.abs(a))), out)


def _acos(x):
    """``acos``: ``acos(2)`` is ``0 + 1.3170i``, as MATLAB's."""
    a = np.asarray(x)
    if np.iscomplexobj(a):
        return np.arccos(a)
    a = a.astype(float)
    far = np.abs(a) > 1
    if not far.any():
        return np.arccos(a)
    return math.pi / 2 - _asin(a)


def _acosh(x):
    """``acosh``: below 1 the answer is complex."""
    a = np.asarray(x)
    if not np.iscomplexobj(a) and np.any(a < 1):
        a = a.astype(complex)
    return np.arccosh(a)


def _atanh(x):
    """``atanh``: past [-1, 1] the answer is complex."""
    a = np.asarray(x)
    if not np.iscomplexobj(a) and np.any(np.abs(a) > 1):
        a = a.astype(complex)
    return np.arctanh(a)


def _sind(x):
    """``sind``: exact at multiples of 180 degrees."""
    a = _real_degrees("sind", x)
    out = np.sin(np.deg2rad(np.remainder(a, 360)))
    return np.where(np.remainder(a, 180) == 0, 0.0, out)


def _cosd(x):
    """``cosd``: exact at odd multiples of 90 degrees."""
    a = _real_degrees("cosd", x)
    out = np.cos(np.deg2rad(np.remainder(a, 360)))
    return np.where(np.remainder(a + 90, 180) == 0, 0.0, out)


def _tand(x):
    """``tand``: ``tand(90)`` is ``Inf``, ``tand(180)`` is 0."""
    a = _real_degrees("tand", x)
    r = np.remainder(a, 180)
    out = np.tan(np.deg2rad(np.where(r == 90, 0.0, r)))
    return np.where(r == 90, np.where(np.remainder(a, 360) == 90, np.inf,
                                      -np.inf), np.where(r == 0, 0.0, out))


def _real_degrees(name: str, x):
    a = np.asarray(x)
    if np.iscomplexobj(a):
        raise MatlabError(f"{name}: Invalid data type. Argument must be "
                          f"real.", "Evans:invalidInputType")
    return a.astype(float)


def _log1p(x):
    a = np.asarray(x)
    if np.iscomplexobj(a) or np.any(a < -1):
        return np.log(1 + a.astype(complex))
    return np.log1p(a)


def _deg2rad(x):
    """``deg2rad``: complex input is scaled too, as MATLAB's is."""
    return np.asarray(x) * (math.pi / 180) if np.iscomplexobj(x) \
        else np.deg2rad(x)


def _rad2deg(x):
    return np.asarray(x) * (180 / math.pi) if np.iscomplexobj(x) \
        else np.rad2deg(x)


def _elementwise_arg(lib, name: str, a, text: bool):
    """An argument of an elementwise function, or MATLAB's refusal."""
    if type(a) is str:
        if text:
            return _char_codes(a)
        raise MatlabError(f"Undefined function '{name}' for input "
                          f"arguments of type 'char'.")
    if isinstance(a, (Str, StrArray, Cell, Struct, StructArray))             or _is_function(a):
        raise MatlabError(f"Undefined function '{name}' for input "
                          f"arguments of type '{lib.f_class(a)}'.")
    return a


class _Library(ClassLibrary, FileLibrary, TableLibrary, DateLibrary,
               StatsLibrary, TextLibrary, CellLibrary,
               SignalLibrary, OptimLibrary, SystemLibrary, SimulinkLibrary,
               PlotLibrary, LanguageLibrary, TypesLibrary,
               ArgumentLibrary, HandleLibrary, MathLibrary, StringLibrary,
               CategoricalLibrary, MorePlotLibrary, CommonLibrary,
               CompatLibrary, ControlLibrary):
    """MATLAB's own functions, with MATLAB's shapes and argument rules."""

    def __init__(self, rt: Runtime) -> None:
        self.rt = rt
        self.names = {n[2:] for n in dir(self) if n.startswith("f_")}
        #: A method's function object → its MATLAB name, for :meth:`Runtime.call`.
        self.func_names = {id(getattr(type(self), f"f_{n}")): n
                           for n in self.names}

    # ── constants ───────────────────────────────────────────────

    f_pi = math.pi

    # NaN and Inf are functions, as in MATLAB: plain ``nan`` is the scalar,
    # ``nan(2, 3)`` an array, ``nan(2, 'single')`` and ``nan(2, 'like', p)``
    # set the class.
    def _float_filled(self, name: str, value: float, dims):
        dims, cls = self._class_argument(dims)
        if cls in _nt.INTS or cls == "logical":
            raise MatlabError(f"{name} accepts only 'double' or 'single', "
                              f"not '{cls}'.")
        if not dims:
            out = value
        else:
            out = self._filled(lambda s: np.full(s, value), dims)
            out = _scalar(out[0]) if np.size(out) == 1 else out
        return _nt.cast(out, "single") if cls == "single" else out

    def f_NaN(self, *dims):
        return self._float_filled("NaN", math.nan, dims)

    def f_Inf(self, *dims):
        return self._float_filled("Inf", math.inf, dims)

    f_nan = f_NaN
    f_inf = f_Inf
    f_i = f_j = 1j

    # true and false are functions, as in MATLAB: plain ``true`` is the
    # scalar, ``true(2, 3)`` a logical array.
    def _logical_filled(self, value: bool, dims):
        dims = list(dims)
        for k, d in enumerate(dims):
            if isinstance(d, str) and d.lower() == "like" and k + 1 < len(
                    dims):
                del dims[k:k + 2]
                break
        if any(isinstance(d, str) for d in dims):
            raise MatlabError("Use true(m, n) or true(m, n, 'like', p); "
                              "a class name is not accepted.")
        if not dims:
            return value
        out = self._filled(lambda s: np.full(s, value, dtype=bool), dims)
        return bool(out.flat[0]) if out.size == 1 else out

    def f_true(self, *dims):
        return self._logical_filled(True, dims)

    def f_false(self, *dims):
        return self._logical_filled(False, dims)

    # ── workspace and session ───────────────────────────────────

    def f_clc(self, *_):
        return None

    def f_clear(self, *names):
        self.rt.clear(tuple(n for n in names if isinstance(n, str)))

    f_clearvars = f_clear

    def f_box(self, *_):
        return None

    f_drawnow = f_box
    f_more = f_pkg = f_beep = f_shg = f_box

    def f_format(self, *args):
        words = "".join(str(a).lower() for a in args)
        known = {"", "short", "long", "shorte", "longe", "shortg", "longg",
                 "shorteng", "longeng", "bank", "hex", "rat", "compact",
                 "loose", "+"}
        if words not in known:
            raise MatlabError(f"Unknown format option '{' '.join(map(str, args))}'.")
        if words in ("compact", "loose", "+"):
            return                       # spacing only: nothing to change
        _FORMAT["long"] = words.startswith("long")
        _FORMAT["e"] = words in ("shorte", "longe")
        _FORMAT["mode"] = (words if words in ("bank", "hex", "rat")
                           else "g" if words in ("shortg", "longg") else None)

    @_nargout
    def f_tic(self, nargout=0):
        """``tic`` restarts the stopwatch; ``t0 = tic`` returns the time as
        a ``uint64`` count of microseconds for ``toc(t0)``, and leaves the
        stopwatch alone, as MATLAB does."""
        now = time.perf_counter()
        if nargout == 0:
            self.rt._tic = now
            return None
        return np.uint64(round(now * 1e6))

    @_nargout
    def f_toc(self, t0=None, nargout=1):
        if t0 is None:
            elapsed = time.perf_counter() - self.rt._tic
        else:
            if not (_nt.is_typed(t0) and _nt.num_class(t0) == "uint64"
                    and np.size(t0) == 1):
                raise MatlabError("The input to toc must be a timer value "
                                  "returned by tic.")
            start = int(np.asarray(t0).reshape(-1)[0]) / 1e6
            elapsed = time.perf_counter() - start
        if nargout == 0:
            print(f"Elapsed time is {elapsed:.6f} seconds.")
            return None
        return elapsed

    # ── files and folders ───────────────────────────────────────

    @_nargout
    def f_cd(self, folder=None, nargout=0):
        if folder is not None:
            self.rt.cd(folder)
            return None
        if nargout:
            return self.rt.folder
        print(self.rt.folder)
        return None

    def f_pwd(self):
        return self.rt.folder

    def f_addpath(self, *folders):
        if not folders:
            raise MatlabError("Not enough input arguments.")
        if not all(isinstance(f, str) for f in folders):
            raise MatlabError("Arguments must contain a character vector.")
        at_end = any(str(f).lower() == "-end" for f in folders)
        added = []
        for f in folders:
            if str(f).startswith("-"):
                continue
            for p in _as_text(f).split(os.pathsep):
                if not p:
                    continue
                if not os.path.isdir(self.rt.resolve(p)):
                    print(f"Warning: Name is nonexistent or not a "
                          f"directory: {self.rt.resolve(p)}")
                    continue
                added.append(self.rt.resolve(p))
        path = [p for p in self.rt.path if p not in added]
        self.rt.path = path + added if at_end else added + path

    def f_rmpath(self, *folders):
        gone = {self.rt.resolve(f) for f in folders}
        self.rt.path = [p for p in self.rt.path if p not in gone]

    @_nargout
    def f_path(self, *args, nargout=0):
        """``path``, ``path(p)`` and ``path(p1, p2)`` (the folders added with
        ``addpath``, as one text joined by ``pathsep``)."""
        if args:
            joined = os.pathsep.join(_as_text(a) for a in args)
            folders = []
            for p in joined.split(os.pathsep):
                p = self.rt.resolve(p) if p else ""
                if p and os.path.isdir(p) and p not in folders:
                    folders.append(p)
            self.rt.path = folders
            return None
        text = os.pathsep.join(self.rt.path)
        if nargout:
            return text
        print("\n\t\tMATLABPATH\n")
        for folder in self.rt.path:
            print("\t" + folder)
        print()
        return None

    def f_pathsep(self):
        return os.pathsep

    def f_filesep(self):
        return os.sep

    def f_genpath(self, folder, *skip):
        """``genpath(folder)``: the folder and every folder below it, joined
        by ``pathsep`` with one at the end. Class (``@``), package (``+``),
        ``private`` and hidden folders are left out, as in MATLAB."""
        top = self.rt.resolve(folder)
        if not os.path.isdir(top):
            return ""
        skipped = set()
        if skip:
            skipped = {s for s in _as_text(skip[0]).split(os.pathsep) if s}
        found: list[str] = []

        def walk(here: str) -> None:
            found.append(here)
            try:
                names = sorted(e.name for e in os.scandir(here)
                               if e.is_dir())
            except OSError:
                return
            for n in names:
                if n[0] in "@+." or n == "private" or n in skipped:
                    continue
                walk(os.path.join(here, n))

        walk(top)
        return "".join(p + os.pathsep for p in found)

    def f_tempdir(self):
        import tempfile
        return os.path.join(tempfile.gettempdir(), "")

    def f_tempname(self, folder=None):
        import tempfile
        import uuid
        where = (tempfile.gettempdir() if folder is None
                 else self.rt.resolve(folder))
        return os.path.join(where, "tp" + uuid.uuid4().hex[:16])

    def f_matlabroot(self):
        """Evans' own install folder (there is no MATLAB here)."""
        return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    @_nargout
    def f_version(self, *option, nargout=1):
        from .. import __version__
        if option:
            what = _as_text(option[0]).lower()
            if what == "-release":
                return __version__
            if what == "-description":
                return "Evans"
            raise MatlabError("Unrecognized option. Use '-release' or "
                              "'-description'.")
        return (__version__, "") if nargout >= 2 else __version__

    @_nargout
    def f_ver(self, name=None, nargout=0):
        from .. import __version__
        info = Struct(Name="Evans", Version=__version__, Release="", Date="")
        if name is not None:
            if _as_text(name).lower() != "evans":
                return np.zeros((0, 0))
            return info
        if nargout:
            return info
        rule = "-" * 72
        print(f"{rule}\nEvans Version {__version__}\n{rule}")
        return None

    def f_mfilename(self, option=None):
        """The running file's name; ``'fullpath'`` adds its folder (no
        extension), ``'fullpathext'`` keeps the extension. ``''`` at the
        prompt."""
        frame = sys._getframe(1)
        name = path = None
        while frame is not None:
            hit = self.rt.frames.get(frame.f_code.co_filename)
            if hit is not None:
                name = hit[0]
                path = self.rt.frame_paths.get(frame.f_code.co_filename)
                break
            frame = frame.f_back
        if name is None and self.rt.script_file:
            path = self.rt.script_file
            name = os.path.splitext(os.path.basename(path))[0]
        if name is None:
            return ""
        what = "" if option is None else _as_text(option).lower()
        if what == "":
            return name
        if what not in ("fullpath", "fullpathext"):
            raise MatlabError("The input must be 'fullpath' or "
                              "'fullpathext'.")
        full = path or os.path.join(self.rt.folder, name + ".m")
        return full if what == "fullpathext" else os.path.splitext(full)[0]

    @_nargout
    def f_run(self, script, nargout=0):
        """``run('file.m')``, ``run('folder/file')`` or ``run file``: the
        script runs in the workspace, from its own folder, and the current
        folder is restored afterwards (even after an error)."""
        text = _as_text(script)
        target = self.rt.resolve(text)
        found = None
        if os.path.dirname(text) == "":
            found = self.rt.find_file(text[:-2] if text.endswith(".m")
                                      else text)
        if os.path.isfile(target) and target.lower().endswith(".m"):
            path = target
        elif os.path.isfile(target + ".m"):
            path = target + ".m"
        elif found:
            path = found
        else:
            raise MatlabError(f"Unable to find file or directory "
                              f"'{text}'.")
        fn = self.rt._file_function(os.path.basename(path)[:-2], path)
        before = self.rt._cwd
        self.rt._cwd = os.path.dirname(path)
        try:
            self.rt.call(fn, (), nargout=0)
        finally:
            self.rt._cwd = before
        return None

    @_nargout
    def f_lastwarn(self, message=None, identifier="", nargout=0):
        if message is not None:
            self.rt.last_warning = (_as_text(message), _as_text(identifier))
            return None
        msg, ident = self.rt.last_warning
        return (msg, ident) if nargout >= 2 else msg

    def f_getReport(self, err, *options):
        if not isinstance(err, MException):
            raise MatlabError("getReport needs the error a catch block "
                              "caught.")
        return err.getReport(*options)

    def f_assignin(self, workspace, name, value):
        where = _as_text(workspace).lower()
        name = _as_text(name)
        if not re.fullmatch(r"[A-Za-z]\w*", name):
            raise MatlabError(f"Invalid variable name '{name}'.")
        if where == "caller":
            frame = sys._getframe(1)
            while frame is not None and not frame.f_code.co_filename \
                    .startswith("<"):
                frame = frame.f_back
            if frame is not None and frame.f_locals is not frame.f_globals:
                raise MatlabError(
                    "assignin('caller', ...) from inside a function is not "
                    "supported in Evans; use 'base' (or return the value).")
        elif where != "base":
            raise MatlabError("The first input must be 'base' or 'caller' "
                              "(the name of a workspace).")
        self.rt.ns[_ns_key(name)] = value
        return None

    def f_fullfile(self, *parts):
        cells = [p for p in parts if isinstance(p, Cell)]
        if cells:
            # A cell of names gives a cell of paths, one per name.
            big = max(cells, key=len)
            if any(len(c) not in (1, len(big)) for c in cells):
                raise MatlabError("Dimensions of arrays being concatenated "
                                  "are not consistent.")
            return Cell([self.f_fullfile(*(
                (p[k if len(p) > 1 else 0]) if isinstance(p, Cell) else p
                for p in parts)) for k in range(len(big))], rows=big.rows)
        path = os.path.join(*(_as_text(p) for p in parts)) if parts else ""
        if os.name == "nt" and "://" not in path:
            path = re.sub(r"(?<!^)\\+", r"\\", path.replace("/", "\\"))
        return path

    @_nargout
    def f_fileparts(self, name, nargout=1):
        name = _as_text(name)
        folder, base = os.path.split(name)
        stem, ext = os.path.splitext(base)
        return (folder, stem, ext)[:nargout] if nargout >= 2 else folder

    def f_isfile(self, name):
        return os.path.isfile(self.rt.resolve(name))

    def f_isfolder(self, name):
        return os.path.isdir(self.rt.resolve(name))

    f_isdir = f_isfolder

    def f_input(self, *_):
        raise MatlabError("input() needs a keyboard; scripts here run "
                          "unattended. Set the value in the script instead.")

    f_keyboard = f_input

    def f_error(self, message="", *args):
        """
        ``error(msg)``, ``error(fmt, args…)`` or ``error(id, fmt, args…)``.
        A first argument shaped ``part:part`` is the identifier only when a
        message follows it, as in MATLAB: ``error('a:b')`` alone is a message.
        """
        if isinstance(message, MException):
            raise MatlabError(message.message, message.identifier)
        if isinstance(message, Mapping):
            raise MatlabError(str(message.get("message", "")),
                              str(message.get("identifier", "")))
        identifier = ""
        if args and isinstance(message, str) and _IDENTIFIER.match(message):
            identifier, message, args = message, args[0], args[1:]
            text = self.f_sprintf(message, *args)       # id given: always a format
        else:
            text = self.f_sprintf(message, *args) if args else str(message)
        raise MatlabError(text, identifier)

    def f_MException(self, identifier, message="", *args):
        text = self.f_sprintf(message, *args) if args else str(message)
        return MException(text, str(identifier))

    def f_rethrow(self, err):
        if not isinstance(err, MException):
            raise MatlabError("rethrow needs the error a catch block caught.")
        raise MatlabError(err.message, err.identifier)

    f_throw = f_rethrow

    def _warning_state(self, identifier: str) -> str:
        states = self.rt.__dict__.setdefault("warning_states", {})
        return states.get(identifier, states.get("all", "on"))

    def _warning_struct(self, entries):
        items = [Struct(identifier=i, state=s) for i, s in entries]
        return items[0] if len(items) == 1 else StructArray(items, rows=len(items))

    @_nargout
    def f_warning(self, *given, nargout=0):
        message, args = (given[0], given[1:]) if given else ("", ())
        states = self.rt.__dict__.setdefault("warning_states", {})
        if not given:                    # warning: the states, not a warning
            if nargout:
                return self._warning_struct(
                    [("all", self._warning_state("all"))])
            print("All warnings have the state "
                  f"'{self._warning_state('all')}'.")
            return None
        if isinstance(message, (Struct, StructArray)):     # warning(s): restore
            for s in ([message] if isinstance(message, Struct) else message):
                ident, state = _as_text(s.get("identifier")), _as_text(s.get("state"))
                if ident == "all":
                    states.clear()
                states[ident] = state
            return None
        word = str(message).lower() if isinstance(message, str) else ""
        if word in ("on", "off", "query", "error"):
            ident = _as_text(args[0]) if args else "all"
            before = self._warning_state(ident)
            if word == "query":
                return self._warning_struct([(ident, before)])
            if ident == "all":
                states.clear()
            states[ident] = word
            return (self._warning_struct([(ident, before)]) if nargout
                    else None)
        identifier = ""
        if args and isinstance(message, str) and _IDENTIFIER.match(message):
            identifier, message, args = message, args[0], args[1:]
        text = self.f_sprintf(message, *args) if args else str(message)
        self.rt.last_warning = (str(text), identifier)
        state = self._warning_state(identifier)
        if state == "error":
            raise MatlabError(str(text), identifier)
        if state != "off":
            print("Warning: " + text)

    def f_assert(self, cond, message="Assertion failed.", *args):
        if not Runtime.truth(cond):
            self.f_error(message, *args)

    # ── text ────────────────────────────────────────────────────

    @_nargout
    def f_disp(self, x, nargout=0):
        """``disp(x)``; with an output, ``s = disp(x)`` is the text."""
        if nargout >= 1:
            import contextlib
            import io
            buffer = io.StringIO()
            with contextlib.redirect_stdout(buffer):
                self.f_disp(x)
            return buffer.getvalue()
        if isinstance(x, _cls.ClassObject):
            _cls.disp_object(self, x)
        elif isinstance(x, str):
            print(x)
        elif isinstance(x, CharMatrix):
            print("\n".join(x.rows))
        elif x is None or (isinstance(x, np.ndarray) and x.size == 0):
            return None
        else:
            if isinstance(x, StructArray) and len(x) == 1 and x.nd is None:
                x = x[0]                    # a 1×1 struct array is a struct
            print(display(x))

    @_named
    def f_display(self, x, *extra, names=None):
        """``display(x)`` shows ``x = ...`` when it is given a variable."""
        if extra:
            raise too_many_inputs()
        name = names[0] if names and names[0] else None
        if name is not None and not isinstance(x, _cls.ClassObject):
            self.rt.show(name, x)
        else:
            self.f_disp(x)

    def f_sprintf(self, fmt, *args) -> str:
        # the elements of a string array are arguments in their own right
        args = tuple(v for a in args
                     for v in (list(a) if isinstance(a, StrArray) else [a]))
        for a in args:
            # c{:} spreads a cell into arguments; the cell itself is not one.
            if isinstance(a, (Cell, Struct, StructArray)):
                kind = "cell" if isinstance(a, Cell) else "struct"
                raise MatlabError(f"Function is not defined for '{kind}' "
                                  f"inputs.")
        text = _sprintf(str(fmt), args)
        return Str(text) if isinstance(fmt, Str) else text

    def f_num2str(self, x, spec=None) -> str:
        if isinstance(x, (Cell, Struct, StructArray)):
            raise MatlabError("Input to num2str must be numeric.")
        if isinstance(x, (str, CharMatrix)):
            return x
        if isinstance(spec, str):
            return self._num2str_format(x, spec)
        arr = np.asarray(x)
        if (spec is None and arr.ndim in (1, 2) and arr.size > 1
                and arr.dtype != object and not np.iscomplexobj(arr)):
            a2 = arr if arr.ndim == 2 else arr.reshape(1, -1)
            fin = a2[np.isfinite(a2)]
            whole = bool(np.all(fin == np.fix(fin))) and fin.size == a2.size
            if a2.shape[0] > 1 or not whole:
                return _num2str_matrix(a2.astype(float))
        values = np.atleast_1d(arr).reshape(-1)
        return "  ".join(_num2str(v, spec) for v in values)

    def _num2str_format(self, x, spec: str):
        """``num2str(A, '%d ')``: the format for every element, one line of
        text for each row of ``A``, without the blanks around the whole."""
        a = np.asarray(x)
        if a.ndim < 2 or a.shape[0] == 1 or np.iscomplexobj(a):
            return str(self.f_sprintf(spec, x)).strip(" \t\n\r\v\f\0")
        lines = [str(self.f_sprintf(spec, row.reshape(1, -1)))
                 for row in a.reshape(a.shape[0], -1, order="F")]
        width = max(map(len, lines))
        lines = [line.ljust(width) for line in lines]
        first = min((len(v) - len(v.lstrip()) for v in lines), default=0)
        last = max(len(v.rstrip()) for v in lines)
        return CharMatrix([v[first:last] for v in lines])

    def f_int2str(self, x):
        if type(x) is str:                      # int2str('a') is '97'
            x = _char_codes(x)
        if _nt.is_int(x) and np.size(x) == 1:
            return str(int(np.asarray(x).reshape(-1)[0]))
        a = np.atleast_1d(np.asarray(x, float))
        # round half away from zero, as MATLAB does (not half to even)
        a = np.sign(a) * np.floor(np.abs(a) + 0.5)
        if a.ndim == 1 and a.size > 1:
            a = a.reshape(1, -1)
        if a.ndim == 2 and a.size > 1:
            return _num2str_matrix(a, negative_pad=False)
        if not a.size:
            return ""
        v = float(a.reshape(-1)[0])
        return str(int(v)) if math.isfinite(v) else (
            "NaN" if math.isnan(v) else "Inf" if v > 0 else "-Inf")

    def f_mat2str(self, x, precision=None, *flags) -> str:
        """``mat2str(A, n, 'class')``: n digits (15 for double, 7 for
        single), and the class name around the text with 'class'."""
        if isinstance(precision, str):
            precision, flags = None, (precision, *flags)
        if any(not isinstance(f, str) or f.lower() != "class"
               for f in flags):
            raise MatlabError("mat2str: The last argument must be 'class'.")
        cls = _nt.num_class(x)
        text = self._mat2str(x, ((7 if cls == "single" else 15)
                                 if precision is None else precision))
        if not flags or isinstance(x, str):
            return text
        if cls is not None:
            return f"{cls}({text})"
        if _is_number(x) and not isinstance(x, (bool, np.bool_)) or (
                isinstance(x, np.ndarray) and x.dtype != bool):
            return f"double({text})"
        return text

    def _mat2str(self, x, precision) -> str:
        if isinstance(precision, str) or _numel(precision) != 1 \
                or np.iscomplexobj(precision) \
                or not float(np.real(precision)) >= 1 \
                or float(precision) != int(precision):
            raise MatlabError("mat2str: The precision must be a positive "
                              "whole number.")
        precision = int(precision)
        if type(x) is str:
            return "'" + x.replace("'", "''") + "'"
        if isinstance(x, Str):
            return '"' + str(x).replace('"', '""') + '"'
        if isinstance(x, CharMatrix):
            return "[" + ";".join(self._mat2str(row, precision)
                                  for row in x.rows) + "]"
        if isinstance(x, (Cell, Struct, StructArray, StrArray)) \
                or _is_function(x):
            raise MatlabError("Input must be a 2-D numeric, char or logical "
                              "array.", "MATLAB:mat2str:TwoDInput")
        if isinstance(x, (bool, np.bool_)):
            return "true" if x else "false"
        if _is_number(x):
            return _mat2str_number(x, precision)
        raw = np.asarray(x)
        if raw.dtype == bool:
            def word(v):
                return "true" if v else "false"
        else:
            def word(v):
                return _mat2str_number(v, precision)
        a = _as2d(x)
        if not a.size and a.shape != (0, 0):
            return f"zeros({a.shape[0]},{a.shape[1]})"
        rows = [" ".join(word(v) for v in row) for row in a]
        text = ";".join(rows)
        return text if a.size == 1 else f"[{text}]"

    @_nargout
    def f_str2num(self, text, nargout=1):
        """``str2num``: the text evaluated as a matrix, ``[]`` when it is
        not one."""
        if isinstance(text, CharMatrix):
            text = ";".join(text.rows)
        if not isinstance(text, str):
            raise MatlabError("Input must be a character vector or string "
                              "scalar.")
        try:
            value = self._run_text(f"[{text}]", {"__ml__": self.rt}, {}, 1)
        except Exception:                                  # noqa: BLE001
            value = None
        ok = value is not None and not isinstance(value, str) and (
            _is_number(value) or isinstance(value, (bool, np.bool_))
            or isinstance(value, np.ndarray) and value.dtype.kind in "biufc")
        out = value if ok else np.zeros((0, 0))
        return (out, ok) if nargout >= 2 else out

    def f_str2double(self, x):
        """``str2double``: text to a number, ``NaN`` when it is not one; a
        cell gives an array of its size."""
        if isinstance(x, Cell):
            r, c = x.dims
            values = [_text_to_double(v) for v in x]
            return _normalise(np.array(values, dtype=complex if any(
                isinstance(v, complex) for v in values) else float
                ).reshape((r, c), order="F")) if values else np.zeros((r, c))
        if isinstance(x, CharMatrix):
            return np.array([_text_to_double(r) for r in x.rows]).reshape(
                -1, 1)
        return _text_to_double(x)

    def f_strcat(self, *parts):
        cells = [p for p in parts
                 if isinstance(p, Cell) and not isinstance(p, StrArray)]
        if cells:
            # With a cell among the inputs the result is a cell, and
            # trailing blanks are kept: strcat({'a '}, 'b') is {'a b'}.
            big = max(cells, key=len)
            n = len(big)
            for c in cells:
                if len(c) not in (1, n):
                    raise MatlabError("Dimensions of arrays being "
                                      "concatenated are not consistent.")
            out = []
            for k in range(n):
                out.append("".join(
                    _as_text(p[k if len(p) > 1 else 0])
                    if isinstance(p, Cell) else _as_text(p)
                    for p in parts))
            return Cell(out, rows=big.rows)
        arrays = [p for p in parts if isinstance(p, StrArray)]
        if arrays:
            # A string array: each element joins the others' (a scalar
            # is repeated); the result is a string array of its shape.
            big = max(arrays, key=len)
            for a in arrays:
                if len(a) not in (1, len(big)):
                    raise MatlabError("Dimensions of arrays being "
                                      "concatenated are not consistent.")
            joined = ["".join(
                _as_text(p[k]) if isinstance(p, StrArray) else _as_text(p)
                for p in parts) for k in range(len(big))]
            return _strarray(joined, big.rows)
        if any(isinstance(p, Str) for p in parts):
            # Only char inputs lose trailing blanks; any string makes the
            # result a string: strcat("a ", 'b') is "a b".
            return Str("".join(_as_text(p) for p in parts))
        many = [p for p in parts if isinstance(p, CharMatrix)]
        if many:                        # row by row; a single row is repeated
            n = len(many[0].rows)
            if any(len(p.rows) != n for p in many):
                raise MatlabError("Dimensions of arrays being concatenated "
                                  "are not consistent.")
            return self.f_char(Cell([self.f_strcat(*(
                p.rows[k] if isinstance(p, CharMatrix) else p
                for p in parts)) for k in range(n)], rows=n))
        return "".join(p.rstrip() if isinstance(p, str) else _as_text(p)
                       for p in parts)

    def _compare_text(self, a, b, same):
        """``strcmp`` and friends: a logical per element when either side
        is a cell, one value otherwise."""
        def alike(x, y):
            if isinstance(x, CharMatrix) and isinstance(y, CharMatrix):
                return len(x.rows) == len(y.rows) and all(
                    same(p, q) for p, q in zip(x.rows, y.rows, strict=True))
            return isinstance(x, str) and isinstance(y, str) and same(x, y)

        ca, cb = isinstance(a, Cell), isinstance(b, Cell)
        if not ca and not cb:
            return bool(alike(a, b))
        shape = a if ca else b
        if (ca and not a) or (cb and not b):
            # An empty cell compares to nothing: an empty logical of its size.
            empty = a if ca and not a else b
            return np.zeros(empty.dims, dtype=bool)
        if ca and cb and len(a) != len(b):
            if len(a) == 1:
                shape = b
            elif len(b) != 1:
                raise MatlabError("Inputs must be the same size or either "
                                  "one can be a scalar cell array.")

        def pick(c, k):
            if isinstance(c, Cell):
                return c[k] if len(c) > 1 else c[0]
            return c

        n = max(len(a) if ca else 1, len(b) if cb else 1)
        values = [bool(alike(pick(a, k), pick(b, k))) for k in range(n)]
        r, c = shape.dims
        if values:
            out = np.array(values, dtype=bool).reshape((c, r)).T
        else:
            out = np.zeros((0, 0), dtype=bool)
        return _normalise(out)

    def f_strcmp(self, a, b):
        return self._compare_text(a, b, lambda x, y: x == y)

    def f_strcmpi(self, a, b):
        return self._compare_text(a, b, lambda x, y: x.lower() == y.lower())

    def f_newline(self):
        return "\n"

    def f_char(self, *args):
        """``char``: one row per text, padded with blanks to a char matrix;
        a cell or char matrix gives a row per element or row."""
        if not args:
            return ""
        rows: list[str] = []
        for a in args:
            if _is_function(a):
                rows.append(self.f_func2str(a))
            elif isinstance(a, Cell):
                for v in a:
                    if isinstance(v, Cell):
                        raise MatlabError("Cell elements must be character "
                                          "arrays.")
                    rows += self._char_rows(v)
            else:
                rows += self._char_rows(a)
        if len(rows) == 1:
            return rows[0]
        if not rows:
            return ""
        width = max(len(r) for r in rows)
        return CharMatrix([r.ljust(width) for r in rows])

    def f_strvcat(self, *args):
        """``strvcat``: like ``char``, but empty texts add no row."""
        rows: list[str] = []
        for a in args:
            for v in (a if isinstance(a, Cell) else [a]):
                if isinstance(v, Cell):
                    raise MatlabError("Cell elements must be character "
                                      "arrays.")
                rows += [r for r in self._char_rows(v) if r]
        if not rows:
            return ""
        if len(rows) == 1:
            return rows[0]
        width = max(len(r) for r in rows)
        return CharMatrix([r.ljust(width) for r in rows])

    @staticmethod
    def _char_rows(x) -> list[str]:
        if isinstance(x, CharMatrix):
            return list(x.rows)
        if isinstance(x, np.ndarray) and x.ndim == 2 and x.shape[0] != 1:
            return [_as_text(row) for row in x]
        return [str(_as_text(x))]

    # ── types ───────────────────────────────────────────────────

    def f_class(self, x) -> str:
        if isinstance(x, (Str, StrArray)):
            return "string"
        if isinstance(x, _cls.ClassObject):
            return x.cls.name
        if isinstance(x, str):
            return "char"
        if _nt.is_typed(x):
            return _nt.num_class(x)
        if isinstance(x, (bool, np.bool_)) or (isinstance(x, np.ndarray)
                                               and x.dtype == bool):
            return "logical"
        if isinstance(x, Cell):
            return "cell"
        if isinstance(x, MapObject):
            return "containers.Map"
        if isinstance(x, InputParser):
            return "inputParser"
        if isinstance(x, (Struct, StructArray)):
            return "struct"
        if isinstance(x, ctl.TransferFunction):
            return "tf"
        if isinstance(x, ctl.StateSpace):
            return "ss"
        if _is_sym(x):
            return "sym"
        if _is_function(x):
            return "function_handle"
        if hasattr(x, "ml_class") and x.ml_class:
            return x.ml_class
        return "double"

    def f_isa(self, x, name):
        if not isinstance(name, str):
            raise MatlabError("The class name must be a character vector or "
                              "string scalar.")
        if isinstance(x, _cls.ClassObject):
            return x.cls.isa(_as_text(name))
        cls = self.f_class(x)
        return cls == name or (name == "numeric" and cls in _NUMERIC_CLASSES) \
            or (name == "float" and cls in ("double", "single")) \
            or (name == "integer" and cls in _nt.INTS) \
            or (name in ("lti", "DynamicSystem") and _is_lti(x))

    def f_isnumeric(self, x):
        return self.f_class(x) in _NUMERIC_CLASSES

    def f_ischar(self, x):
        return isinstance(x, CharMatrix) or (isinstance(x, str)
                                             and not isinstance(x, Str))

    def f_iscell(self, x):
        return isinstance(x, Cell) and not isinstance(x, StrArray)

    def f_isstruct(self, x):
        return isinstance(x, (Struct, StructArray))

    def f_islogical(self, x):
        return self.f_class(x) == "logical"

    def f_fieldnames(self, s):
        if isinstance(s, (str, Cell, np.ndarray, np.generic, bool, int,
                          float, complex)) or _is_function(s):
            raise MatlabError(
                f"Invalid input argument of type '{self.f_class(s)}'. Input "
                f"must be a structure or a Java or COM object.",
                "MATLAB:fieldnames:InvalidInput")
        if isinstance(s, StructArray):
            s = s[0] if s else dict.fromkeys(s.fields)
        return Cell(s.keys(), rows=len(s))           # a column, as MATLAB's

    def f_struct(self, *pairs):
        """
        ``struct('a', 1)`` is one struct. A cell value spreads over a struct
        array, one element each: ``struct('a', {1, 2})`` is 1×2, and
        ``{{1, 2}}`` is how a field holds the cell itself.
        """
        if len(pairs) == 1 and isinstance(pairs[0], (Struct, StructArray)):
            return pairs[0]
        if len(pairs) == 1 and isinstance(pairs[0], np.ndarray) \
                and pairs[0].shape == (0, 0):
            return StructArray()                    # struct([]): 0×0
        if len(pairs) % 2:
            raise MatlabError("Field and value input arguments must come in "
                              "pairs.", "MATLAB:struct:FieldValuePairs")
        names, values = pairs[0::2], pairs[1::2]
        if not all(isinstance(k, str) for k in names):
            raise MatlabError("Field names must be character vectors or "
                              "string scalars.",
                              "MATLAB:struct:InvalidFieldName")
        # A string array is one value, not a cell to spread.
        values = tuple(Cell([v]) if isinstance(v, StrArray) else v
                       for v in values)
        shapes = {tuple(v.nd) if v.nd is not None else v.dims
                  for v in values if isinstance(v, Cell) and len(v) != 1}
        if len(shapes) > 1:
            raise MatlabError("Array dimensions of input values must match.")
        shape = shapes.pop() if shapes else None
        if shape is None:
            return Struct({k: v[0] if isinstance(v, Cell) else v
                           for k, v in zip(names, values, strict=False)})
        out = StructArray(
            (Struct({k: (v[i] if len(v) != 1 else v[0])
                     if isinstance(v, Cell) else v
                     for k, v in zip(names, values, strict=False)})
             for i in range(math.prod(shape))), rows=shape[0])
        out.fields = tuple(names)
        if len(shape) > 2:                  # struct('a', N-D cell): N-D
            out.nd = shape
        return out

    def f_cell(self, *dims):
        if not dims:
            return Cell()
        sizes = self._sizes(dims)
        if len(sizes) > 2:
            out = Cell((np.zeros((0, 0)) for _ in range(math.prod(sizes))),
                       rows=sizes[0])
            out.nd = tuple(sizes)
            return out
        r, c = sizes
        out = Cell((np.zeros((0, 0)) for _ in range(r * c)), rows=r)
        if r * c == 0 and (r, c) != (0, 0):
            out.empty_dims = (r, c)
        return out

    def f_num2cell(self, x, dim=None):
        """``num2cell(A)``: a cell per element; ``num2cell(A, 2)``: one per
        row."""
        if isinstance(x, CharMatrix):
            cells = self.f_num2cell(x.codes(), dim)
            return Cell([_chars.to_chars(v) for v in cells], rows=cells.rows)
        a = _as_array(x)
        if dim is not None:
            a = _as2d(a)
            dims = {int(d) for d in np.asarray(dim, float).reshape(-1)}
            if a.ndim > 2 or not dims <= {1, 2}:
                raise MatlabError("num2cell: the dimension must be 1 or 2, "
                                  "of a matrix.")
            if dims == {1}:
                return Cell((_scalar(a[:, [j]]) for j in range(a.shape[1])),
                            rows=1)
            if dims == {2}:
                return Cell((_scalar(a[[i], :]) for i in range(a.shape[0])),
                            rows=a.shape[0])
            return Cell([a], rows=1)
        if a.ndim > 2:                      # an N-D array stays N-D
            out = Cell((_scalar(v) for v in a.reshape(-1, order="F")),
                       rows=a.shape[0])
            out.nd = a.shape
            return out
        a = _as2d(a)
        return Cell((_scalar(v) for v in a.reshape(-1, order="F")),
                    rows=a.shape[0])

    # ── sizes ───────────────────────────────────────────────────

    @_nargout
    def f_size(self, x, dim=None, nargout=1):
        dims = _dims_of(x)
        if dim is not None:
            if isinstance(dim, np.ndarray) and dim.size > 1:
                d = np.asarray(dim, float).reshape(-1)
                if np.all(np.isfinite(d) & (d >= 1) & (d == np.round(d))):
                    wanted = [int(v) for v in d]     # [2 1] keeps its order
                else:
                    wanted = list(dim_arg(dim, vector_ok=True))
            else:
                wanted = [dim_arg(dim)]
            picked = [dims[d - 1] if d <= len(dims) else 1 for d in wanted]
            return picked[0] if len(picked) == 1 else np.array(
                picked, dtype=float)
        if nargout >= 2:
            # The last output stands for every dimension from there on.
            return _fold_dims(dims, nargout)
        return np.array(dims, dtype=float)

    def f_length(self, x):
        dims = _dims_of(x)
        return 0 if 0 in dims else max(dims)

    def f_numel(self, x):
        return _numel(x)

    def f_ndims(self, x):
        return len(_dims_of(x))

    def f_isempty(self, x):
        return _numel(x) == 0

    def f_isscalar(self, x):
        return _numel(x) == 1

    def f_isvector(self, x):
        dims = _dims_of(x)
        return len(dims) == 2 and (dims[0] == 1 or dims[1] == 1) \
            and dims[0] * dims[1] >= 1

    def f_isrow(self, x):
        dims = _dims_of(x)
        return len(dims) == 2 and dims[0] == 1

    def f_iscolumn(self, x):
        dims = _dims_of(x)
        return len(dims) == 2 and dims[1] == 1

    # ── construction ────────────────────────────────────────────

    @staticmethod
    def _sizes(dims) -> list[int]:
        """
        The size arguments of ``zeros(2, 3, 4)`` or ``zeros([2 3 4])`` as a
        list of at least two non-negative ints, trailing 1s dropped; a
        single size ``n`` means ``n×n``. Class names are skipped.
        """
        dims = [d for d in dims if not isinstance(d, str)]
        if not dims:
            return [1, 1]
        if len(dims) == 1:
            sizes = _size_values(dims[0])
            if not sizes:
                return [0, 0]                 # zeros([]) is 0×0
        else:
            sizes = []
            for d in dims:
                values = _size_values(d)
                if len(values) > 1:
                    raise MatlabError("Size inputs must be scalar.",
                                      "MATLAB:NonScalarInput")
                sizes.append(values[0] if values else 0)
        if len(sizes) == 1:
            sizes = sizes * 2
        sizes = [max(d, 0) for d in sizes]     # a negative size is 0
        while len(sizes) > 2 and sizes[-1] == 1:
            sizes.pop()
        return sizes

    @classmethod
    def _dims(cls, dims) -> tuple[int, int]:
        sizes = cls._sizes(dims)
        if len(sizes) > 2:
            raise MatlabError(f"{_size_text(sizes)}: this function takes "
                              f"matrix (2-D) sizes only.")
        return (sizes[0], sizes[1])

    def _filled(self, fill, dims):
        sizes = self._sizes(dims)
        if len(sizes) > 2:
            return fill(tuple(sizes))
        r, c = sizes
        return _normalise_row(fill((r, c)), True) if r == 1 else fill((r, c))

    @staticmethod
    def _class_argument(dims) -> tuple[tuple, str | None]:
        """``zeros(2, 3, 'int8')`` / ``zeros(2, 'like', p)``: the class."""
        dims = list(dims)
        cls = None
        for k, d in enumerate(dims):
            if isinstance(d, str) and d.lower() == "like" and k + 1 < len(
                    dims):
                cls = _nt.num_class(dims[k + 1])
                del dims[k:k + 2]
                break
        else:
            for d in dims:
                if isinstance(d, str):
                    if d in _nt.INTS or d in ("single", "double",
                                              "logical"):
                        cls = d
                    elif d != "like":
                        raise MatlabError(f"Invalid data type '{d}': use "
                                          f"'double', 'single' or an "
                                          f"integer class.")
            dims = [d for d in dims if not isinstance(d, str)]
        return tuple(dims), cls

    def f_zeros(self, *dims):
        dims, cls = self._class_argument(dims)
        out = self._filled(np.zeros, dims)
        return self._of_class(out, cls)

    @staticmethod
    def _of_class(out, cls):
        """``zeros``/``ones``'s array in the class its arguments named."""
        if cls == "logical":
            return bool(out[0]) if np.size(out) == 1 else out.astype(bool)
        out = _scalar(out[0]) if np.size(out) == 1 else out
        return _nt.cast(out, cls) if cls and cls != "double" else out

    def f_ones(self, *dims):
        dims, cls = self._class_argument(dims)
        return self._of_class(self._filled(np.ones, dims), cls)

    def f_eye(self, *dims):
        dims, cls = self._class_argument(dims)
        r, c = self._dims(dims)
        out = 1 if (r, c) == (1, 1) else np.eye(r, c)
        return self._of_class(out, cls) if cls else out

    def f_rand(self, *dims):
        dims, cls = self._class_argument(dims)
        # Column by column, as MATLAB: a seeded rand(2) is the same matrix.
        out = self._filled(lambda s: np.random.rand(
            math.prod(s)).reshape(s, order="F"), dims)
        out = float(out[0]) if np.size(out) == 1 else out
        return _nt.cast(out, cls) if cls in ("single",) else out

    def f_randn(self, *dims):
        dims, cls = self._class_argument(dims)
        out = self._filled(lambda s: np.random.randn(*s), dims)
        out = float(out[0]) if np.size(out) == 1 else out
        return _nt.cast(out, cls) if cls in ("single",) else out

    def f_linspace(self, a, b, n=100):
        if _numel(a) > 1 or _numel(b) > 1:
            # Vector end points: one row of n points per pair.
            A, B = np.asarray(a, float).reshape(-1), np.asarray(b, float).reshape(-1)
            if A.size != B.size and 1 not in (A.size, B.size):
                raise MatlabError("Inputs must be scalars or vectors of "
                                  "the same length.")
            A, B = np.broadcast_arrays(A, B)
            if int(n) == 1:             # n = 1 gives the upper limit
                return _normalise(B.reshape(-1, 1))
            return _normalise(np.linspace(A, B, max(int(n), 1), axis=1))
        if int(n) == 1:
            return float(b)
        out = np.linspace(float(a), float(b), max(int(n), 0))
        return out if out.size else out.reshape(1, 0)

    def f_logspace(self, a, b, n=50):
        # MATLAB's special case: an end of exactly pi means "up to π",
        # not up to 10^π — the grid ``freqz`` wants for (0, π].
        end = math.log10(math.pi) if float(b) == math.pi else float(b)
        return np.logspace(float(a), end, int(n))

    def f_repmat(self, x, m, *more):
        sizes = self._sizes((m,) + more)
        if isinstance(x, (Cell, StructArray, Struct, Str)):
            if isinstance(x, Struct):
                x = StructArray([x])
            elif isinstance(x, Str):
                x = StrArray([x])
            reps = tuple(max(int(n), 0) for n in sizes)

            def tile(P):                # numpy's tile would prepend axes
                P = P.reshape(P.shape + (1,) * (len(reps) - P.ndim))
                return np.tile(P, reps + (1,) * (P.ndim - len(reps)))
            out = _remap_cells("repmat", x, tile)
            if isinstance(out, StructArray) and not out:
                out.fields = tuple(x[0]) if x else tuple(x.fields)
            return out
        if len(sizes) > 2 or _is_nd(x):
            n_dims = max(len(sizes), len(_dims_of(x)))
            base = _padded(x, n_dims)
            reps = sizes + [1] * (n_dims - len(sizes))
            return _nd(np.tile(base, reps))
        m, n = sizes
        if isinstance(x, str):
            if int(m) < 1:
                return ""
            if int(m) == 1:
                return x * max(int(n), 0)
            return CharMatrix([x * max(int(n), 0)] * int(m))
        if isinstance(x, CharMatrix):
            rows = [r * max(int(n), 0) for r in x.rows] * max(int(m), 0)
            return CharMatrix(rows) if len(rows) > 1 else (
                rows[0] if rows else "")
        return _normalise_row(np.tile(_as2d(x), (int(m), int(n))), True)

    def f_reshape(self, x, *dims):
        free = None
        if len(dims) == 1:
            if _numel(dims[0]) < 2:
                raise MatlabError("Size vector must have at least two "
                                  "elements.",
                                  "MATLAB:getReshapeDims:sizeVector")
            dims = [int(d) for d in np.atleast_1d(dims[0])]
        else:
            sizes = []
            for i, d in enumerate(dims):
                if isinstance(d, np.ndarray) and d.size == 0:
                    free = i                       # reshape(A, [], n)
                    sizes.append(1)
                else:
                    sizes.append(int(_scalar_of(d)))
            dims = sizes
        total = _numel(x)
        if free is not None:
            known = math.prod(dims[:free] + dims[free + 1:])
            if known == 0 or total % known:
                raise MatlabError("Product of known dimensions, "
                                  f"{known}, must divide the number of "
                                  "elements.")
            dims[free] = total // known
        if math.prod(dims) != total:
            raise MatlabError("reshape: the new size must hold as many "
                              "elements as the old one. Put [] for one size "
                              "and Evans works it out.")
        while len(dims) > 2 and dims[-1] == 1:
            dims.pop()
        if isinstance(x, Cell):
            out = type(x)(x, rows=dims[0])
            out.nd = tuple(dims) if len(dims) > 2 else None
            if not len(x) and len(dims) == 2 and tuple(dims) != (0, 0):
                out.empty_dims = (dims[0], dims[1])
            return out
        out = _as2d(x).reshape(-1, order="F").reshape(dims, order="F")
        if len(dims) > 2:
            return out
        return _normalise_row(out, True)

    def f_cat(self, dim, *xs):
        d = dim_arg(dim)
        if d == 1:
            return self.rt.concat([[x] for x in xs])
        if d == 2:
            return self.rt.concat([list(xs)])
        if any(isinstance(x, (Cell, Struct, StructArray)) for x in xs):
            return _cat_cells(d, xs)
        if any(not (_is_number(x) or isinstance(x, np.ndarray))
               for x in xs):
            raise MatlabError("cat: along dimension 3 and up, Evans joins "
                              "numeric, logical and cell arrays.")
        return self.rt.cat_arrays(d, xs)

    def f_permute(self, x, order):
        perm = [int(v) - 1 for v in np.atleast_1d(order)]
        n = len(perm)
        if sorted(perm) != list(range(n)):
            raise MatlabError("Permutation vector must contain all "
                              "dimension indices exactly once.")
        dims = _dims_of(x)
        if n < len(dims):
            raise MatlabError("ORDER must have at least N elements for an "
                              "N-D array.")
        if isinstance(x, Cell):
            dims = dims + (1,) * (n - len(dims))
            grid = np.empty(dims, dtype=object)
            for pos, v in enumerate(x):
                grid.reshape(-1, order="F")[pos] = v
            moved = np.transpose(grid, perm)
            shape = moved.shape
            out = Cell((moved[np.unravel_index(k, shape, order="F")]
                        for k in range(moved.size)), rows=shape[0])
            while len(shape) > 2 and shape[-1] == 1:
                shape = shape[:-1]
            out.nd = shape if len(shape) > 2 else None
            return out
        return _nd(np.transpose(_padded(x, n), perm))

    def f_squeeze(self, x):
        dims = _dims_of(x)
        if len(dims) <= 2:
            return x
        kept = [d for d in dims if d != 1]
        if len(kept) == 1:
            kept = [kept[0], 1]                 # 1×1×n squeezes to a column
        elif not kept:
            kept = [1, 1]
        if isinstance(x, Cell):
            out = Cell(x, rows=kept[0])
            out.nd = tuple(kept) if len(kept) > 2 else None
            return out
        return _nd(x.reshape(kept))

    def f_diag(self, x, k=0):
        a = np.asarray(x)
        if a.ndim == 2 and min(a.shape) > 1:
            return np.diag(a, int(k)).reshape(-1, 1)
        return np.diag(a.reshape(-1), int(k))

    def f_horzcat(self, *xs):
        return self.rt.concat([list(xs)])

    def f_vertcat(self, *xs):
        return self.rt.concat([[x] for x in xs])

    @staticmethod
    def _flip_grid(x, cols: bool):
        """A char, cell or struct array flipped left-right (``cols``) or
        upside down; ``None`` for anything else."""
        if type(x) is str:
            return x[::-1] if cols else x
        if isinstance(x, CharMatrix):
            return CharMatrix([r[::-1] for r in x.rows] if cols
                              else x.rows[::-1])
        if isinstance(x, (Cell, StructArray)):
            return _remap_cells(
                "fliplr" if cols else "flipud", x,
                (lambda P: P[:, ::-1]) if cols else (lambda P: P[::-1, :]))
        return None

    def f_fliplr(self, x):
        out = self._flip_grid(x, True)
        if out is not None:
            return out
        a = np.asarray(x)
        if a.ndim == 0:
            return x
        return a[::-1] if a.ndim == 1 else a[:, ::-1]

    def f_flipud(self, x):
        out = self._flip_grid(x, False)
        if out is not None:
            return out
        a = np.asarray(x)
        return x if a.ndim < 2 else a[::-1, :]

    def f_flip(self, x, dim=None):
        if isinstance(x, (Cell, StructArray)) and (
                dim is not None or x.nd is not None):
            # along dimension ``dim``, else along the first that is not 1
            def flipped(P):
                axis = (dim_arg(dim) - 1 if dim is not None else next(
                    (i for i, n in enumerate(P.shape) if n != 1), 0))
                return P if axis >= P.ndim else np.flip(P, axis)
            return _remap_cells("flip", x, flipped)
        if dim is None and (type(x) is str or isinstance(
                x, (CharMatrix, Cell, StructArray))):
            r, _ = x.ml_shape() if isinstance(x, CharMatrix) else (
                (1, 0) if type(x) is str else x.dims)
            return self.f_fliplr(x) if r == 1 else self.f_flipud(x)
        a = np.asarray(x)
        if a.ndim == 0:
            if dim is not None:
                dim_arg(dim)
            return x
        if dim is not None or a.ndim > 2:
            axis = self._nd_axis(a if a.ndim > 2 else _as2d(a), dim)
            b = a if a.ndim > 2 else _as2d(a)
            return b if axis >= b.ndim else _nd(np.flip(b, axis))
        return a[::-1] if a.ndim == 1 or a.shape[0] == 1 else a[::-1, :]

    # ── elementwise maths ───────────────────────────────────────

    def _ew(fn, text=False):                   # noqa: N805 — helper
        """
        An elementwise function of numbers. With ``text`` a char vector is
        read as its character codes, as MATLAB's ``abs`` and ``floor`` read
        it; otherwise text, cells, structs and handles are refused the way
        MATLAB refuses them.
        """
        nin = fn.nin if isinstance(fn, np.ufunc) else None

        def wrapper(self, *args):
            if nin is not None and len(args) != nin:
                raise MatlabError("Not enough input arguments."
                                  if len(args) < nin
                                  else "Too many input arguments.")
            args = tuple(_elementwise_arg(self, wrapper.ml_name, a, text)
                         for a in args)
            with np.errstate(divide="ignore", invalid="ignore"):
                out = fn(*args)
            return _scalar(out) if np.ndim(out) == 0 else out
        wrapper.ml_name = getattr(fn, "__name__", "")
        wrapper.elementwise = True
        return wrapper

    f_abs = _ew(np.abs, text=True)
    f_sqrt = _ew(np.emath.sqrt)
    f_exp = _ew(np.exp)
    f_log = _ew(np.emath.log)
    f_log10 = _ew(np.emath.log10)
    _log2 = _ew(np.emath.log2)

    @_nargout
    def f_log2(self, x, nargout=1):
        """``[f, e] = log2(x)``: ``x = f .* 2.^e`` with ``0.5 <= |f| < 1``."""
        if nargout < 2:
            return self._log2(x)
        x = _elementwise_arg(self, "log2", x, False)
        a = np.asarray(x)
        if a.dtype.kind not in "fiub":
            raise MatlabError("[f, e] = log2(x) needs real numbers.")
        f, e = np.frexp(a if a.dtype == np.float32 else a.astype(float))
        e = np.where(np.isfinite(f), e, 0).astype(f.dtype)
        return _scalar(f) if a.ndim == 0 else f, _scalar(e) if a.ndim == 0 else e

    f_log2.elementwise = True
    f_sin = _ew(np.sin)
    f_cos = _ew(np.cos)
    f_tan = _ew(np.tan)
    f_asin = _ew(_asin)
    f_acos = _ew(_acos)
    f_asinh = _ew(np.arcsinh)
    f_acosh = _ew(_acosh)
    f_atanh = _ew(_atanh)
    f_sec = _ew(lambda x: 1 / np.cos(x))
    f_csc = _ew(lambda x: 1 / np.sin(x))
    f_cot = _ew(lambda x: 1 / np.tan(x))
    f_sind = _ew(_sind)
    f_cosd = _ew(_cosd)
    f_tand = _ew(_tand)
    f_expm1 = _ew(np.expm1)
    f_log1p = _ew(_log1p)
    f_atan = _ew(np.arctan)
    f_atan2 = _ew(np.arctan2)
    f_sinh = _ew(np.sinh)
    f_cosh = _ew(np.cosh)
    f_tanh = _ew(np.tanh)
    f_floor = _ew(_by_parts(np.floor), text=True)
    f_ceil = _ew(_by_parts(np.ceil), text=True)
    f_fix = _ew(_by_parts(np.trunc), text=True)
    f_sign = _ew(_sign)
    f_real = _ew(np.real, text=True)
    f_imag = _ew(np.imag, text=True)
    f_conj = _ew(np.conj, text=True)
    f_angle = _ew(_angle)
    f_hypot = _ew(np.hypot)
    f_deg2rad = _ew(_deg2rad)
    f_rad2deg = _ew(_rad2deg)
    f_isnan = _ew(np.isnan, text=True)
    f_isinf = _ew(np.isinf, text=True)
    f_isfinite = _ew(np.isfinite, text=True)
    f_mod = _ew(lambda a, b: np.where(
        np.asarray(b) == 0, a, np.mod(_real_only("mod", a, b), b)), text=True)
    f_rem = _ew(lambda a, b: np.where(
        np.asarray(b) == 0, np.nan, np.fmod(_real_only("rem", a, b), b)),
        text=True)
    f_mag2db = _ew(lambda m: 20 * np.log10(m))
    f_db2mag = _ew(lambda d: 10 ** (np.asarray(d) / 20))
    del _ew
    for _name, _fn in list(locals().items()):
        if getattr(_fn, "elementwise", False) and _name.startswith("f_"):
            _fn.ml_name = _name[2:]
    del _name, _fn

    def f_db(self, x, *args):
        """``db(x)``, ``db(x, 'voltage' | 'power')``, ``db(x, R)``: the
        level in decibels of an amplitude (its size, so the sign and phase
        do not count) or of a power."""
        kind, args = "voltage", list(args)
        if args and isinstance(args[0], str):
            text = _as_text(args.pop(0)).lower()
            kind = next((k for k in ("voltage", "power")
                         if text and k.startswith(text)), None)
            if kind is None:
                raise MatlabError("db: the signal type is 'voltage' or "
                                  "'power'.")
        if len(args) > (1 if kind == "voltage" else 0):
            raise MatlabError("Too many input arguments.")
        x = np.asarray(_elementwise_arg(self, "db", x, False))
        with np.errstate(divide="ignore", invalid="ignore"):
            if kind == "power":
                if np.iscomplexobj(x) or np.any(x < 0):
                    raise MatlabError("db: a power cannot be negative.")
                out = 10 * np.log10(x)
            else:
                out = 20 * np.log10(np.abs(x))
                if args:
                    R = np.asarray(args[0], float)
                    if np.any(R <= 0):
                        raise MatlabError("db: the resistance R must be "
                                          "positive.")
                    out = out - 10 * np.log10(R)
        return _scalar(out) if np.ndim(out) == 0 else out

    def f_round(self, x, digits=0):
        if type(x) is str:                      # round('a') is 97
            x = _char_codes(x)
        a = np.asarray(x, dtype=complex if np.iscomplexobj(x) else float)
        scale = 10.0 ** int(digits)

        def half_away(v):
            return round_half_away(v * scale) / scale
        out = (half_away(a.real) + 1j * half_away(a.imag)
               if np.iscomplexobj(a) else half_away(a))
        return _scalar(out) if out.ndim == 0 else out

    def f_isreal(self, x):
        if getattr(x, "_ml_complex", False):     # complex(a, 0)
            return False
        return not np.iscomplexobj(x) or bool(np.all(np.imag(x) == 0))

    # ── reductions ──────────────────────────────────────────────

    @staticmethod
    def _axis(a: np.ndarray, dim):
        if dim is not None:
            return dim_arg(dim) - 1
        if a.ndim == 1 or a.shape[0] == 1:
            return None
        return 0

    @staticmethod
    def _nd_axis(a: np.ndarray, dim) -> int:
        """The axis an N-D reduction runs along: ``dim``, else the first
        dimension of size other than 1."""
        if dim is not None:
            return dim_arg(dim) - 1
        return next((i for i, n in enumerate(a.shape) if n != 1), 0)

    def _reduce_nd(self, fn, a: np.ndarray, dim):
        axis = self._nd_axis(a, dim)
        if axis >= a.ndim:                       # size 1 there
            a = a.reshape(a.shape + (1,) * (axis + 1 - a.ndim))
        return _nd(np.expand_dims(fn(a, axis=axis), axis))

    def _reduce(self, fn, x, dim=None):
        a = np.asarray(x)
        if a.ndim == 0:
            a = a.reshape(1)
        if isinstance(dim, str) and dim.lower() in (
                "omitnan", "includenan", "omitmissing", "includemissing",
                "double", "native", "default"):
            raise MatlabError(f"The '{dim}' option is not supported in "
                              f"Evans yet.")
        if dim is not None:
            dim = dim_arg(dim, all_ok=True, vector_ok=True)
        if dim == "all":
            # sum(A, 'all'): every element, whatever the shape.
            return self._reduce(fn, a.reshape(-1, order="F"))
        if isinstance(dim, tuple):
            # sum(A, [1 2]): reduce over several dimensions at once
            axes = tuple(d - 1 for d in dim)
            if a.ndim <= axes[-1]:
                a = a.reshape(a.shape + (1,) * (axes[-1] + 1 - a.ndim))
            if a.ndim == 1:
                a = a.reshape(1, -1)
            return _nd(np.expand_dims(fn(a, axis=axes), axes))
        if a.size == 0:
            if a.ndim >= 2 and (a.shape != (0, 0) or dim is not None):
                # zeros(0, 3) sums to 1×3, mean to 1×3 NaN (not one value)
                axis = (int(dim) - 1 if dim is not None
                        else next(i for i, n in enumerate(a.shape) if n != 1))
                if axis >= a.ndim > 2:
                    return a
                if axis < a.ndim:
                    import warnings
                    with warnings.catch_warnings(), np.errstate(all="ignore"):
                        warnings.simplefilter("ignore")
                        out = np.expand_dims(fn(a, axis=axis), axis)
                    return _nd(out)
            return fn(np.zeros(0))
        if a.ndim > 2:
            return self._reduce_nd(fn, a, dim)
        if dim is not None:
            return _normalise(self._reduce_along(fn, a, dim))
        out = fn(a if a.ndim > 1 and dim is not None or a.ndim > 1 and
                 a.shape[0] > 1 else a.reshape(-1), axis=self._axis(a, dim))
        return _normalise(np.asarray(out)) if np.ndim(out) else _scalar(out)

    @staticmethod
    def _reduce_along(fn, a: np.ndarray, dim) -> np.ndarray:
        """
        ``fn`` down dimension ``dim`` of ``a`` as a matrix, keeping that
        dimension at size 1 — MATLAB's shape: ``sum(A, 2)`` is a column,
        ``sum(row, 1)`` the row itself, and a dimension past the second
        has size 1, so reducing along it leaves ``a`` as it is.
        """
        A = _as2d(a)
        axis = dim_arg(dim) - 1
        if axis >= 2:
            return fn(A[..., None], axis=2)
        return np.expand_dims(fn(A, axis=axis), axis)

    @staticmethod
    def _nan_flag(name: str, args: tuple, most: int) -> tuple[list, bool]:
        """
        A reduction's arguments without its NaN flag, and whether the flag
        says to omit NaN: ``mean(x, 2, 'omitnan')``. The default includes it.
        """
        rest, omit = [], False
        for a in args:
            flag = a.lower() if isinstance(a, str) else None
            if flag in ("omitnan", "omitmissing"):
                omit = True
            elif flag in ("includenan", "includemissing"):
                omit = False
            else:
                rest.append(a)
        if len(rest) > most:
            raise MatlabError(f"Too many input arguments to {name}.")
        return rest, omit

    @staticmethod
    def _quiet(fn):
        """``fn`` without numpy's warnings for an all-NaN slice."""
        import warnings

        def run(a, axis=None):
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", RuntimeWarning)
                return fn(a, axis=axis)
        return run

    def f_sum(self, x, *args):
        rest, omit = self._nan_flag("sum", args, 1)
        return self._reduce(np.nansum if omit else np.sum, x, *rest)

    def f_prod(self, x, dim=None):
        return self._reduce(np.prod, x, dim)

    def f_mean(self, x, *args):
        rest, omit = self._nan_flag("mean", args, 1)
        return self._reduce(self._quiet(np.nanmean) if omit else np.mean,
                            x, *rest)

    def f_median(self, x, *args):
        rest, omit = self._nan_flag("median", args, 1)
        return self._reduce(self._quiet(np.nanmedian) if omit else np.median,
                            x, *rest)

    def f_std(self, x, *args):
        rest, omit = self._nan_flag("std", args, 2)
        w = rest[0] if rest else 0
        dim = rest[1] if len(rest) > 1 else None
        if _numel(w) > 1:
            raise MatlabError("std: Evans does not support a weight vector; "
                              "use 0 or 1.")
        ddof = 0 if w else 1
        if not omit:
            def plainstd(a, axis=None):
                axes = (range(a.ndim) if axis is None
                        else axis if isinstance(axis, tuple) else (axis,))
                n = math.prod(a.shape[k] for k in axes)
                # One value has a deviation of 0, not NaN.
                return np.std(a, axis=axis, ddof=min(ddof, max(n - 1, 0)))
            return self._reduce(plainstd, x, dim)

        def nanstd(a, axis=None):
            # One value has a deviation of 0, as std(5) does.
            n = np.sum(~np.isnan(a), axis=axis)
            var = np.nanvar(a, axis=axis) * n / np.maximum(n - ddof, 1)
            return np.sqrt(var)
        return self._reduce(self._quiet(nanstd), x, dim)

    def _cumulative_nd(self, fn, a: np.ndarray, dim):
        axis = self._nd_axis(a, dim)
        return a.copy() if axis >= a.ndim else fn(a, axis=axis)

    def _cum(self, name, fn, x, args):
        """``cumsum(x, dim, 'reverse')`` and the like: ``fn`` running along
        ``dim`` (or the first non-singleton one), backwards for
        ``'reverse'``, forwards for ``'forward'`` (the default)."""
        dim, reverse = None, False
        for arg in args:
            word = arg.lower() if isinstance(arg, str) else None
            if word in ("reverse", "forward"):
                reverse = word == "reverse"
            elif dim is None:
                dim = arg                  # other text: dim_arg refuses it
            else:
                raise MatlabError(f"Too many input arguments to {name}.")
        a = np.asarray(x)
        if reverse:
            axis = (dim_arg(dim) - 1 if dim is not None
                    else self._nd_axis(a, None) if a.ndim > 2
                    else (-1 if a.ndim <= 1 or a.shape[0] == 1 else 0))
            if a.ndim == 1 or (a.ndim == 2 and dim is None
                               and a.shape[0] == 1):
                axis = -1
            if axis >= max(a.ndim, 2) or (axis >= a.ndim and a.ndim > 2):
                return a.copy()
            if axis >= a.ndim:                   # a vector, dim past it
                return a.copy()
            out = np.flip(fn(np.flip(a, axis), axis=axis), axis)
            return out
        return self._cumulative_dispatch(fn, a, dim)

    def _cumulative_dispatch(self, fn, a, dim):
        if a.ndim > 2:
            return self._cumulative_nd(fn, a, dim)
        if dim is not None:
            return _normalise_row(self._cumulative(fn, a, dim), True)
        return fn(a, axis=self._axis(a, dim) or 0) if a.ndim > 1             else fn(a)

    def f_cumsum(self, x, *args):
        return self._cum("cumsum", np.cumsum, x, args)

    def f_cumprod(self, x, *args):
        return self._cum("cumprod", np.cumprod, x, args)

    def f_cummax(self, x, *args):
        return self._cum("cummax", _cum_extreme(np.maximum), x, args)

    def f_cummin(self, x, *args):
        return self._cum("cummin", _cum_extreme(np.minimum), x, args)

    @staticmethod
    def _cumulative(fn, a: np.ndarray, dim) -> np.ndarray:
        """``cumsum(x, dim)`` on ``x`` as a matrix; past dim 2, ``x`` itself."""
        A = _as2d(a)
        axis = dim_arg(dim) - 1
        return A.copy() if axis >= 2 else fn(A, axis=axis)

    def f_diff(self, x, n=1, dim=None):
        if dim is not None:
            axis = dim_arg(dim) - 1
            a = np.asarray(x)
            a = np.atleast_2d(a) if a.ndim < 2 else a
            if axis >= a.ndim:                 # one element along it
                return np.zeros(a.shape[:1] + (0,))
            return np.diff(a, int(n), axis=axis)
        if np.ndim(x) == 0:
            return np.zeros((0, 0))       # diff(5) is [], as MATLAB's
        out = np.diff(np.asarray(x), int(n), axis=0 if np.ndim(x) > 1
                      and np.shape(x)[0] > 1 else -1)
        return out.reshape(1, 0) if out.ndim == 1 and not out.size else out

    def f_any(self, x, dim=None):
        return self._logical_reduce(np.any, x, dim)

    def f_all(self, x, dim=None):
        return self._logical_reduce(np.all, x, dim)

    def _logical_reduce(self, fn, x, dim):
        """``all`` and ``any``: down each column of a matrix, as ``sum``."""
        if isinstance(x, str):
            x = (np.array([[ord(c) for c in x]], float) if x
                 else np.zeros((0, 0)))
        if dim is not None:
            dim = dim_arg(dim, all_ok=True, vector_ok=True)
        if dim == "all":
            return bool(fn(np.asarray(x)))
        if isinstance(dim, tuple):
            dim = np.array(dim, float) if len(dim) > 1 else dim[0]
        out = self._reduce(fn, x, dim)
        if isinstance(out, np.generic):
            return bool(out)
        return out

    @staticmethod
    def _arg_index(key, arg, axis, include):
        """Index of the extreme along ``axis``: NaN never wins, unless
        ``include`` ('includenan'), when the first NaN does."""
        if key.dtype.kind != "f":
            return arg(key, axis=axis)
        nan = np.isnan(key)
        idx = arg(np.where(nan, -np.inf if arg is np.argmax else np.inf,
                           key), axis=axis)
        if include:
            idx = np.where(nan.any(axis=axis), np.argmax(nan, axis=axis), idx)
        return idx

    def _extreme_vecdim(self, arg, a, dims, include):
        """``max(A, [], [1 2])``: the extreme over several dimensions at once."""
        axes = tuple(d - 1 for d in dims)
        if a.ndim <= axes[-1]:
            a = a.reshape(a.shape + (1,) * (axes[-1] + 1 - a.ndim))
        k = len(axes)
        moved = np.moveaxis(a, axes, tuple(range(a.ndim - k, a.ndim)))
        flat = moved.reshape(moved.shape[:a.ndim - k] + (-1,))
        key = np.abs(flat) if np.iscomplexobj(flat) else flat
        idx = self._arg_index(key, arg, -1, include)
        vals = np.take_along_axis(flat, np.expand_dims(idx, -1), -1)[..., 0]
        return _nd(np.expand_dims(vals, axes))

    def _extreme(self, pick, arg, x, other, dim, nargout, include=False):
        if other is not None and _numel(other) > 0:
            if not include:                  # NaN is skipped: max(NaN, 1) is 1
                pick = np.fmax if pick is np.maximum else np.fmin
            out = pick(np.asarray(x), np.asarray(other))
            return _scalar(out) if np.ndim(out) == 0 else out
        a = np.asarray(x)
        if dim is not None:
            dim = dim_arg(dim, all_ok=True, vector_ok=True)
            if dim == "all":             # max(A, [], 'all'): every element
                return self._extreme(pick, arg, a.reshape(-1, order="F"),
                                     None, None, nargout, include)
            if isinstance(dim, tuple):
                if nargout >= 2:
                    raise MatlabError("[M, I] = max(A, [], vecdim) is not "
                                      "supported in Evans yet; use one "
                                      "dimension or 'all'.")
                if a.size == 0:
                    return np.zeros((0, 0))
                return self._extreme_vecdim(arg, a, dim, include)
        if a.size == 0:
            # An empty dimension stays empty; any other is reduced to 1.
            shape = list(a.shape if a.ndim > 2 else _as2d(a).shape)
            axis = dim - 1 if dim is not None else next(
                (k for k, n in enumerate(shape) if n != 1), 0)
            if axis < len(shape) and shape[axis]:
                shape[axis] = 1
            empty = np.zeros(shape)
            return (empty, empty.copy()) if nargout >= 2 else empty
        if np.iscomplexobj(a):
            key = np.abs(a)
        else:
            key = a
        if a.ndim > 2:
            axis = self._nd_axis(a, dim)
            if axis >= a.ndim:                     # size 1 there: a itself
                return (a, np.ones(a.shape)) if nargout >= 2 else a
            idx = np.expand_dims(self._arg_index(key, arg, axis, include),
                                 axis)
            values = _nd(np.take_along_axis(a, idx, axis))
            return (values, _nd(idx + 1.0)) if nargout >= 2 else values
        if dim is not None:
            a, key = _as2d(a), _as2d(key)
            if dim > 2:                            # size 1 there: a itself
                out = _normalise(a)
                return (out, _normalise(np.ones(a.shape))) if nargout >= 2                     else out
        elif a.ndim <= 1 or a.shape[0] == 1:
            flat, k = a.reshape(-1), key.reshape(-1)
            i = int(self._arg_index(k, arg, 0, include))
            value = _scalar(flat[i])
            return (value, i + 1) if nargout >= 2 else value
        axis = (int(dim) - 1) if dim is not None else 0
        idx = self._arg_index(key, arg, axis, include)
        values = np.take_along_axis(a, np.expand_dims(idx, axis), axis)
        values = _normalise(values)
        return (values, _normalise(np.expand_dims(idx, axis) + 1.0))             if nargout >= 2 else values

    @_nargout
    def f_max(self, x, other=None, dim=None, *flags, nargout=1):
        other, dim, include = _nan_flags("max", other, dim, flags)
        return self._extreme(np.maximum, np.argmax, x, other, dim, nargout,
                             include)

    @_nargout
    def f_min(self, x, other=None, dim=None, *flags, nargout=1):
        other, dim, include = _nan_flags("min", other, dim, flags)
        return self._extreme(np.minimum, np.argmin, x, other, dim, nargout,
                             include)

    @_nargout
    def f_sort(self, x, *args, nargout=1):
        """
        ``sort(A)``, ``sort(A, dim)``, ``sort(..., 'descend')``.

        Complex values sort by magnitude, then by angle in (−π, π], as
        MATLAB's do; numpy's own order is by real part.
        """
        if isinstance(x, Str):
            return (x, 1.0) if nargout >= 2 else x     # one string
        if isinstance(x, (Struct, StructArray)):
            raise MatlabError("Undefined function 'sort' for input "
                              "arguments of type 'struct'.",
                              "MATLAB:UndefinedFunction")
        if isinstance(x, Cell):
            return self._sort_cellstr(x, args, nargout)
        if isinstance(x, CharMatrix):
            # A char matrix sorts its columns by character code.
            codes = np.array([[float(ord(c)) for c in r] for r in x.rows])
            out = self.f_sort(codes, *args, nargout=max(nargout, 1))
            vals = np.asarray(out[0] if nargout >= 2 else out)
            text = CharMatrix(["".join(chr(int(v)) for v in row)
                               for row in vals])
            return (text, out[1]) if nargout >= 2 else text
        if type(x) is str:
            # A char vector sorts by character code and stays text.
            if len(x) < 2:
                return (x, 1.0 if x else np.zeros((0, 0)))                     if nargout >= 2 else x
            out = self.f_sort(np.array([float(ord(c)) for c in x]), *args,
                              nargout=max(nargout, 1))
            vals = out[0] if nargout >= 2 else out
            text = "".join(chr(int(v)) for v in np.asarray(vals).reshape(-1))
            return (text, out[1]) if nargout >= 2 else text
        a = np.asarray(x)
        dims = [d for d in args if not isinstance(d, str)]
        modes = [m for m in args if isinstance(m, str)]
        for m in modes:
            if m.lower() not in ("ascend", "descend"):
                raise MatlabError("Sorting direction must be 'ascend' or "
                                  "'descend'.", "MATLAB:sort:sortDirection")
        if a.ndim == 0 and not isinstance(x, str):
            if dims:
                dim_arg(dims[0])
            return (x, 1.0) if nargout >= 2 else x      # sort(3) is 3
        was_row = False
        if dims:
            d = dim_arg(dims[0])
            if d > max(2, a.ndim):
                return (a, np.ones(a.shape)) if nargout >= 2 else a
            was_row = a.ndim == 1
            a = _as2d(a) if a.ndim <= 2 else a
            axis = d - 1
        elif a.ndim > 2:
            axis = self._nd_axis(a, None)
        else:
            axis = -1 if a.ndim == 1 or a.shape[0] == 1 else 0
        down = bool(modes) and modes[0].lower() == "descend"
        given = a
        if down:                   # sorted backwards, equal values keep their order
            a = np.flip(a, axis=axis)
        if np.iscomplexobj(a):
            by_angle = np.argsort(np.angle(a), axis=axis, kind="stable")
            magnitude = np.take_along_axis(np.abs(a), by_angle, axis)
            order = np.take_along_axis(
                by_angle, np.argsort(magnitude, axis=axis, kind="stable"),
                axis)
        else:
            order = np.argsort(a, axis=axis, kind="stable")
        if down:
            order = a.shape[axis] - 1 - np.flip(order, axis=axis)
        values = np.take_along_axis(given, order, axis)
        index = order + 1.0
        if was_row:
            values, index = values.reshape(-1), index.reshape(-1)
        return (values, index) if nargout >= 2 else values

    def _sort_cellstr(self, x, args: tuple, nargout: int):
        """``sort`` of a cell array of char vectors (or a string array):
        by character code, the cell shape kept, ``[s, i] = sort(c)`` too."""
        if not all(isinstance(v, str) for v in x):
            raise MatlabError("Input argument must be a cell array of "
                              "character vectors.", "MATLAB:sort:cellNotStr")
        modes = [m for m in args if isinstance(m, str)]
        dims = [d for d in args if not isinstance(d, str)]
        for m in modes:
            if m.lower() not in ("ascend", "descend"):
                raise MatlabError("Sorting direction must be 'ascend' or "
                                  "'descend'.", "MATLAB:sort:sortDirection")
        sign = -1.0 if modes and modes[0].lower().startswith("desc") else 1.0
        rank = {w: float(i) for i, w in enumerate(sorted({str(v) for v in x}))}
        keys = np.array([rank[str(v)] for v in x]) * sign
        found = []

        def order(P):
            k = keys[P.astype(int)] if P.size else P
            _, index = self.f_sort(k, *dims, nargout=2)
            index = np.asarray(index, float).reshape(P.shape)
            found.append(index)
            d = dim_arg(dims[0]) if dims else 1 + next(
                (i for i, n in enumerate(P.shape) if n != 1), 0)
            if d > P.ndim:
                return P
            return np.take_along_axis(P, index.astype(int) - 1, d - 1)

        out = _remap_cells("sort", x, order)
        if nargout >= 2:
            return out, _normalise(found[0])
        return out

    @_nargout
    def f_unique(self, x, *options, nargout=1):
        from .lib_cells import unique_values
        if isinstance(x, StrArray):
            x = Cell(list(x), rows=x.rows)      # (plain text, then back)
            return _restring_like(unique_values(x, options, nargout),
                                  Str(""))
        return unique_values(x, options, nargout)

    @_nargout
    def f_find(self, x, n=None, direction=None, nargout=1):
        a = np.asarray(x)
        if a.shape == (0, 0) and (n is None or isinstance(n, str)
                                  or _numel(n) == 1):
            empty = np.zeros((0, 0))                # find([]) is []
            return (empty,) * nargout if nargout >= 2 else empty
        idx = np.nonzero(a.reshape(-1, order="F"))[0] + 1.0
        if isinstance(n, str):                      # find(x, 'last')
            n, direction = None, n
        word = "first" if direction is None else (
            direction.lower() if isinstance(direction, str) else "")
        if word not in ("first", "last"):
            raise MatlabError("Direction must be 'first' or 'last'.")
        if n is not None:
            count = _scalar_of(n)
            if not (np.isfinite(count) and count >= 1 and count == int(count)):
                raise MatlabError("Second argument must be a positive "
                                  "scalar integer.")
            count = int(count)
            idx = idx[-count:] if word == "last" else idx[:count]
        elif word == "last":
            idx = idx[-1:]
        # A row stays a row; a column, a matrix and an empty 0×k are columns.
        column = a.ndim > 2 or (a.ndim == 2 and (
            a.shape[0] > 1 or (a.shape[0] == 0 and a.shape[1] >= 1)))
        if nargout >= 2:                 # [row, col, v] = find(A)
            rows = a.shape[0] if a.ndim >= 2 else 1
            k = idx.astype(int) - 1
            v = a.reshape(-1, order="F")[k]
            out = [(k % rows + 1.0), (k // rows + 1.0), v]
            if column:
                out = [o.reshape(-1, 1) for o in out]
            return tuple(_normalise(o) for o in out[:nargout])
        if column:
            idx = idx.reshape(-1, 1)
        elif not idx.size and (a.size > 1 or a.shape == (1, 0)):
            return idx.reshape(1, 0)         # no hit in a row: 1×0
        return idx

    @staticmethod
    def _integrand(x, y, dim):
        """``trapz``'s inputs: the samples, their spacing, and the axis."""
        if y is None:
            x, y = None, x
        elif dim is None and _numel(y) == 1 and _numel(x) > 1:
            x, y, dim = None, x, y             # trapz(Y, dim)
        Y = np.asarray(y)
        if Y.ndim == 0:
            Y = Y.reshape(1)
        if Y.ndim == 2 and dim is None and Y.shape[0] == 1:
            Y = Y.reshape(-1)
        axis = (dim_arg(dim) - 1) if dim is not None and Y.ndim == 2 else (
            0 if Y.ndim == 2 and Y.shape[0] > 1 else -1)
        if x is None:
            return Y, {"dx": 1.0}, axis
        if _numel(x) == 1:
            return Y, {"dx": float(_scalar_of(x))}, axis
        xs = np.asarray(x, float).reshape(-1)
        if xs.size != Y.shape[axis]:
            raise MatlabError("The length of X must equal the length of Y "
                              "along the dimension being integrated.")
        return Y, {"x": xs}, axis

    def f_trapz(self, x, y=None, dim=None):
        from scipy.integrate import trapezoid
        Y, step, axis = self._integrand(x, y, dim)
        if axis >= Y.ndim:                    # a size-1 dimension: area 0
            return _normalise(np.zeros(Y.shape))
        out = trapezoid(Y, axis=axis, **step)
        if Y.ndim == 2 and np.ndim(out) == 1:
            out = np.expand_dims(out, axis)    # trapz(A, 2) is a column
        return _normalise(np.asarray(out)) if np.ndim(out) else _scalar(out)

    def f_cumtrapz(self, x, y=None, dim=None):
        from scipy.integrate import cumulative_trapezoid
        if y is None and _numel(x) == 0:
            return np.zeros(np.shape(x) if np.ndim(x) == 2 else (0, 0))
        Y, step, axis = self._integrand(x, y, dim)
        return cumulative_trapezoid(Y, axis=axis, initial=0, **step)

    def f_interp1(self, *args):
        """
        ``interp1(x, v, xq[, method][, extrapolation])`` or
        ``interp1(v, xq)``. Outside the samples the answer is NaN unless
        extrapolation is asked for — except for 'spline', 'pchip' and
        'makima', which extrapolate by default, as in MATLAB.
        """
        from scipy import interpolate
        if len(args) > 5:
            raise too_many_inputs()
        first_text = next((k for k, a in enumerate(args)
                           if isinstance(a, str)), len(args))
        data, options = args[:first_text], args[first_text:]
        if len(data) == 2:
            v, xq = data
            r, c = _shape(v)
            x = np.arange(1.0, (r * c if 1 in (r, c) else r) + 1)
        elif len(data) >= 3:
            x, v, xq = data[:3]
            options = args[3:]
        else:
            raise MatlabError("interp1 needs sample points and values.")
        method = "linear"
        fill = math.nan
        extrapolate = None
        for opt in options:
            if isinstance(opt, str):
                word = opt.lower().lstrip("*")
                if word == "extrap":
                    extrapolate = True
                else:
                    method = word
            else:
                fill, extrapolate = float(_scalar_of(opt)), False
        if extrapolate is None:
            extrapolate = method in ("spline", "pchip", "cubic", "makima")
        x = np.asarray(x, float).reshape(-1)
        if x.size < 2:
            raise MatlabError("The grid vectors must contain at least two "
                              "sample points.", "MATLAB:interp1:NotEnoughPts"
                              )
        V = np.asarray(v)
        if V.ndim == 2 and 1 in V.shape:
            V = V.reshape(-1)
        if V.shape[0] != x.size:
            raise MatlabError("The length of the sample points X must match "
                              "the number of values V.",
                              "MATLAB:interp1:YInvalidNumRows")
        order = np.argsort(x, kind="stable")
        x, V = x[order], V[order]
        if np.any(np.diff(x) == 0):
            raise MatlabError("The grid vectors must contain unique points.")
        q = np.asarray(xq, float)
        if method in ("spline",):
            f = interpolate.CubicSpline(x, V, axis=0)
        elif method in ("pchip", "cubic"):
            f = interpolate.PchipInterpolator(x, V, axis=0)
        elif method == "makima":
            f = interpolate.Akima1DInterpolator(x, V, axis=0, method="makima")
        elif method == "nearest":
            # a tie between two samples goes to the upper one, as MATLAB's
            # does (scipy's goes down)
            mid = (x[:-1] + x[1:]) / 2

            def f(t, x=x, V=V, mid=mid):
                return V[np.clip(np.searchsorted(mid, t, side="right"),
                                 0, len(x) - 1)]
        elif method in ("linear", "previous", "next"):
            f = interpolate.interp1d(x, V, kind=method, axis=0,
                                     bounds_error=False,
                                     fill_value="extrapolate" if extrapolate
                                     else fill, assume_sorted=True)
        else:
            raise MatlabError(f"Invalid interpolation method '{method}'.")
        flat = q.reshape(-1)
        out = np.asarray(f(flat))
        if not extrapolate:
            outside = (flat < x[0]) | (flat > x[-1])
            out[outside] = fill
        if V.ndim == 1:
            out = out.reshape(q.shape)
            return _scalar(out) if out.ndim == 0 else out
        return out

    # ── linear algebra and polynomials ──────────────────────────

    def f_inv(self, a):
        if _is_lti(a):
            return _lti_inverse(a)
        a = _as2d(a)
        try:
            return _normalise(np.linalg.inv(a))
        except np.linalg.LinAlgError:
            if a.ndim != 2 or a.shape[0] != a.shape[1]:
                raise
            # MATLAB warns and gives Inf, as for 1/0.
            print("Warning: Matrix is singular to working precision.")
            return _normalise(np.full(a.shape, np.inf))

    def f_det(self, a):
        d = np.real_if_close(np.linalg.det(_as2d(a)))
        return complex(d) if np.iscomplexobj(d) else float(d)

    def f_rank(self, a):
        a = _as2d(a)
        return int(np.linalg.matrix_rank(a)) if a.size else 0

    def f_trace(self, a):
        M = _as2d(a)
        if M.shape[0] != M.shape[1]:
            raise MatlabError("Matrix must be square.")
        return _scalar(np.trace(M))

    def f_norm(self, x, p=2):
        if _is_lti(x):
            return _lti_norm(x, p)
        if isinstance(p, str):
            key = p.lower()
            if key not in ("inf", "-inf", "fro"):
                raise MatlabError("The norm type must be a number, Inf, "
                                  "-Inf or 'fro'.")
            p = {"inf": np.inf, "-inf": -np.inf, "fro": "fro"}[key]
        else:
            pa = np.asarray(p)
            if pa.size != 1 or np.iscomplexobj(pa):
                raise MatlabError("The norm type must be a real scalar or "
                                  "'fro'.")
            p = float(pa.reshape(-1)[0])
        a = np.asarray(x)
        if a.ndim > 2:
            raise MatlabError("Input must be 2-D.")
        if a.ndim == 0 or (a.ndim == 2 and 1 in a.shape):
            a = a.reshape(-1)                 # a vector, row or column
        if a.size == 0:
            return 0.0
        if a.ndim == 1:
            return float(np.linalg.norm(a, 2 if p == "fro" else p))
        if p not in (1.0, 2.0, np.inf, "fro"):
            raise MatlabError("The only matrix norms available are 1, 2, "
                              "inf, and 'fro'.")
        return float(np.linalg.norm(a, p))

    @_nargout
    def f_eig(self, a, *more, nargout=1):
        """``eig(A)``, ``eig(A, B)`` for ``A*v = lambda*B*v``, and the options
        for the form of ``D``."""
        words = [str(m).lower() for m in more if isinstance(m, str)]
        others = [m for m in more if not isinstance(m, str)]
        known = {"vector", "matrix", "balance", "nobalance", "chol", "qz"}
        for word in words:
            if word not in known:
                raise MatlabError(f"eig: unknown option '{word}'. Use 'vector' "
                                  "or 'matrix'.")
        if len(others) > 1:
            raise too_many_inputs()
        out = self._eig_two(a, others[0], nargout, "qz" in words) if others \
            else self._eig_one(a, nargout)
        if nargout >= 2 and "vector" in words:
            return (out[0], np.diag(_as2d(out[1])).reshape(-1, 1), *out[2:])
        if nargout < 2 and "matrix" in words:
            return _normalise(np.diag(np.asarray(out).reshape(-1)))
        return out

    @staticmethod
    def _eig_two(a, b, nargout, qz=False):
        import scipy.linalg as la
        A, B = _as2d(a), _as2d(b)
        if A.shape != B.shape or A.shape[0] != A.shape[1]:
            raise MatlabError("eig(A, B) needs two square matrices of the same size.")
        if not (np.all(np.isfinite(A)) and np.all(np.isfinite(B))):
            raise MatlabError("Input matrix contains NaN or Inf.")
        same = [np.array_equal(m, m.conj().T) for m in (A, B)]
        d = np.sqrt(np.maximum(np.diag(B).real, 0.0))
        if all(same) and A.size and not qz and np.all(d > 0):
            # Stiffness and mass: v'*B*v is 1. This way loses digits when B is
            # nearly singular, whatever the units of its rows.
            weights = np.linalg.eigvalsh(B / np.outer(d, d))
            if weights[0] > 1e-8 * weights[-1]:
                vals, vecs = la.eigh(A, B)
                if nargout < 2:
                    return vals.reshape(-1, 1)
                return (vecs, np.diag(vals), vecs)[:nargout]
        vals, left, right = la.eig(A, B, left=True)
        # The biggest entry of each vector is 1.
        left, right = (v / np.max(abs(v.real) + abs(v.imag), axis=0)
                       if v.size else v for v in (left, right))
        if not np.any(vals.imag):
            vals = vals.real
        if nargout < 2:
            return vals.reshape(-1, 1)
        return (np.real_if_close(right), np.diag(vals),
                np.real_if_close(left))[:nargout]

    @staticmethod
    def _eig_one(a, nargout):
        if _is_lti(a):
            return api.pole(a).reshape(-1, 1)
        M = _as2d(a)
        if M.size and M.shape[0] == M.shape[1] and np.all(
                np.isfinite(M)) and np.array_equal(M, M.conj().T):
            # A symmetric (Hermitian) matrix: real eigenvalues, ascending.
            vals, vecs = np.linalg.eigh(M)
        else:
            vals, vecs = np.linalg.eig(M)
        vals = np.real_if_close(vals)
        if nargout >= 3:                       # W: the left eigenvectors
            try:
                left = np.linalg.inv(vecs).conj().T
            except np.linalg.LinAlgError:
                raise MatlabError("eig: this matrix has no full set of "
                                  "eigenvectors, and Evans needs one for "
                                  "[V, D, W].") from None
            left = left / np.linalg.norm(left, axis=0)
            return (np.real_if_close(vecs), np.diag(vals),
                    np.real_if_close(left))
        if nargout >= 2:
            return np.real_if_close(vecs), np.diag(vals)
        return vals.reshape(-1, 1)

    def f_kron(self, a, b):
        return _normalise(np.kron(_as2d(a), _as2d(b)))

    def f_roots(self, p):
        a = np.asarray(p)
        if a.ndim > 1 and 1 not in a.shape and a.size:
            raise MatlabError("Input to ROOTS must be a vector.",
                              "MATLAB:roots:NonVectorInput")
        a = a.astype(complex if np.iscomplexobj(a) else float).reshape(-1)
        if not a.any():
            return np.zeros((0, 0))        # no polynomial, no roots
        return np.roots(a).reshape(-1, 1)

    def f_poly(self, r):
        # A vector of roots, row or column (roots returns a column), or a
        # square matrix for its characteristic polynomial.
        r = np.asarray(r)
        if r.size == 0:
            return 1.0                 # poly([]) is 1: no roots
        if r.ndim != 2 or 1 in r.shape:
            r = r.reshape(-1)
        return np.real_if_close(np.poly(r))

    @_nargout
    def f_polyval(self, p, x, S=None, mu=None, nargout=1):
        """``[y, delta] = polyval(p, x, S, mu)``: ``delta`` is the standard
        error of a new observation at ``x``."""
        if mu is not None:
            centre, spread = np.asarray(mu, float).reshape(-1)
            x = (np.asarray(x) - centre) / spread
        y = self._polyval(p, x)
        if nargout < 2:
            return y
        if not isinstance(S, Mapping):
            raise MatlabError("S is required to compute error estimates.")
        n = _numel(p)
        rows = np.vander(np.asarray(x, float).reshape(-1), n)
        E = np.linalg.solve(np.atleast_2d(S["R"]).T, rows.T)
        delta = np.sqrt(1 + np.sum(E ** 2, axis=0)) * float(S["normr"]) \
            / math.sqrt(float(S["df"])) if float(S["df"]) else \
            np.full(len(rows), np.inf)
        return y, _scalar(delta.reshape(np.shape(y)))

    @staticmethod
    def _polyval(p, x):
        pa = np.asarray(p)
        if pa.ndim > 1 and 1 not in pa.shape and pa.size:
            raise MatlabError("The first input, p, must be a vector.",
                              "MATLAB:polyval:InvalidP")
        out = np.polyval(np.asarray(p).reshape(-1), x)
        return _scalar(out) if np.ndim(out) == 0 else out

    @_nargout
    def f_polyfit(self, x, y, n, nargout=1):
        """``[p, S, mu] = polyfit(x, y, n)``: ``S`` is for ``polyval``'s
        error estimate; with ``mu``, ``p`` is in ``(x - mu(1))/mu(2)``."""
        if _numel(x) != _numel(y):
            raise MatlabError("X and Y vectors must be the same size.",
                              "MATLAB:polyfit:XYSizeMismatch")
        if _numel(x) == 0:
            raise MatlabError("polyfit: X and Y must not be empty.",
                              "MATLAB:polyfit:XYEmpty")
        u, v = np.asarray(x).reshape(-1), np.asarray(y).reshape(-1)
        if nargout < 2:
            return np.polyfit(u, v, int(n))
        mu = None
        if nargout > 2:
            mu = np.array([[np.mean(u)], [np.std(u, ddof=1)]])
            u = (u - mu[0, 0]) / mu[1, 0]
        p = np.polyfit(u, v, int(n))
        V = np.vander(u.astype(float), int(n) + 1)
        residual = v - V @ p
        total = float(np.sum((v - np.mean(v)) ** 2))
        normr = float(np.linalg.norm(residual))
        S = Struct(R=np.linalg.qr(V, mode="r"),
                   df=float(max(0, u.size - int(n) - 1)), normr=normr,
                   rsquared=1 - normr ** 2 / total if total else np.nan)
        return (p, S, mu)[:nargout]

    def f_conv(self, a, b, shape="full"):
        for v in (a, b):
            va = np.asarray(v)
            if va.ndim > 1 and 1 not in va.shape and va.size:
                raise MatlabError("A and B must be vectors.",
                                  "MATLAB:conv:AorBNotVector")
        u = np.atleast_1d(np.asarray(a)).reshape(-1)
        v = np.atleast_1d(np.asarray(b)).reshape(-1)
        if not u.size or not v.size:
            return np.zeros((0, 0))            # conv([], v) is empty
        full = np.convolve(u, v)
        shape = str(shape).lower()
        if shape == "same":              # the central part, as long as u
            start = int(math.ceil((v.size - 1) / 2))
            out = full[start:start + u.size]
        elif shape == "valid":
            out = full[v.size - 1:u.size] if u.size >= v.size else \
                np.zeros(0)
        else:
            out = full
        # Shaped like the longer input (b on a tie), as in
        # MATLAB; 'same' is shaped like u.
        like = a if shape == "same" or u.size > v.size else b
        column = _shape(like)[1] == 1 and _numel(like) > 1
        return out.reshape(-1, 1) if column else out

    @_nargout
    def f_deconv(self, a, b, nargout=1):
        u = np.atleast_1d(np.asarray(a)).reshape(-1)
        q, r = np.polydiv(u, np.atleast_1d(np.asarray(b)).reshape(-1))
        # MATLAB's remainder is as long as the dividend, zeros in front.
        r = np.concatenate([np.zeros(max(u.size - r.size, 0)), r])
        return (q, r) if nargout >= 2 else q

    @_nargout
    def f_meshgrid(self, x, y=None, z=None, nargout=1):
        xv = np.asarray(x).reshape(-1)
        yv = xv if y is None else np.asarray(y).reshape(-1)
        if z is not None or nargout >= 3:
            zv = xv if z is None else np.asarray(z).reshape(-1)
            if z is None and y is not None:
                zv = yv
            grids = np.meshgrid(xv, yv, zv)             # ny × nx × nz
            return tuple(_nd(g) for g in grids[:nargout]) \
                if nargout >= 2 else _nd(grids[0])
        X, Y = np.meshgrid(xv, yv)
        out = (_normalise(X), _normalise(Y))
        return out[:nargout] if nargout >= 2 else out[0]

    @_nargout
    def f_ndgrid(self, *xs, nargout=1):
        """``[X1, …, Xn] = ndgrid(x1, …, xn)``: grids with x1 down the rows."""
        if not xs:
            raise MatlabError("Not enough input arguments.")
        vectors = [np.asarray(v, float).reshape(-1) for v in xs]
        n = max(len(vectors), nargout)
        if len(vectors) == 1:
            vectors = vectors * max(n, 2)
        if nargout <= 1 and len(xs) == 1:
            return vectors[0].reshape(-1, 1)
        grids = np.meshgrid(*vectors, indexing="ij")
        out = tuple(_nd(g) for g in grids[:max(nargout, 1)])
        return out if nargout >= 2 else out[0]

    # ── signal processing ───────────────────────────────────────

    @staticmethod
    def _along(x, dim=None) -> tuple[np.ndarray, int]:
        """
        ``x`` as 2-D and the axis an operation runs along: ``dim``, else
        the first dimension that is not 1 — down the columns of a matrix,
        along a vector whichever way it lies.
        """
        A = _as2d(np.asarray(x))
        if dim is not None and _numel(dim):
            return A, dim_arg(dim) - 1
        return A, (0 if A.shape[0] != 1 or A.shape[1] == 1 else 1)

    @staticmethod
    def _length(n):
        return None if n is None or _numel(n) == 0 else int(_scalar_of(n))

    def f_fft(self, x, n=None, dim=None):
        if isinstance(x, (str, Cell, Struct, StructArray)):
            raise MatlabError("Invalid data type. First argument must be "
                              "numeric or logical.")
        A, axis = self._along(x, dim)
        if axis > 1:
            return x
        size = self._length(n)
        if size == 0 or (size is None and A.shape[axis] == 0):
            # fft([]) is [], and fft(x, 0) is empty along the transform.
            shape = list(A.shape)
            shape[axis] = 0
            return np.zeros(shape)
        return _normalise(np.fft.fft(A, n=size, axis=axis))

    def f_ifft(self, x, *args):
        if isinstance(x, (str, Cell, Struct, StructArray)):
            raise MatlabError("Invalid data type. First argument must be "
                              "numeric or logical.")
        symmetric = any(str(a).lower() == "symmetric" for a in args
                        if isinstance(a, str))
        nums = [a for a in args if not isinstance(a, str)]
        A, axis = self._along(x, nums[1] if len(nums) > 1 else None)
        if axis > 1:
            return x
        n = self._length(nums[0] if nums else None)
        n = A.shape[axis] if n is None else n
        if n == 0:
            shape = list(A.shape)
            shape[axis] = 0
            return np.zeros(shape)
        # The spectrum actually transformed: x cut or zero-padded to n.
        if n <= A.shape[axis]:
            X = np.take(A, range(n), axis=axis)
        else:
            pad = [(0, 0), (0, 0)]
            pad[axis] = (0, n - A.shape[axis])
            X = np.pad(A, pad)
        if symmetric:
            half = np.take(X, range(n // 2 + 1), axis=axis)
            return _normalise(np.fft.irfft(half, n=n, axis=axis))
        out = np.fft.ifft(X, axis=axis)
        # MATLAB returns a real signal when the spectrum is exactly
        # conjugate-symmetric, as a real signal's always is.
        mirror = np.roll(np.flip(X, axis=axis), 1, axis=axis)
        if np.array_equal(X, np.conj(mirror)):
            out = out.real
        return _normalise(out)

    def _shift(self, fn, x, dim):
        a = np.asarray(x)
        if dim is not None:
            axis = dim_arg(dim) - 1
            if axis > 1:                      # size 1 there: x itself
                return x
            return _normalise(fn(_as2d(a), axes=axis))
        return x if a.ndim == 0 else fn(a)

    def f_fftshift(self, x, dim=None):
        return self._shift(np.fft.fftshift, x, dim)

    def f_ifftshift(self, x, dim=None):
        return self._shift(np.fft.ifftshift, x, dim)

    @_nargout
    def f_filter(self, b, a, x=None, zi=None, dim=None, nargout=1):
        from scipy.signal import lfilter

        from .lib_signal import DigitalFilter
        if isinstance(b, DigitalFilter):            # y = filter(d, x)
            if x is not None or nargout > 1:
                raise MatlabError("Use y = filter(d, x) with a designfilt "
                                  "filter.")
            A, axis = self._along(a, None)
            y = b.apply(A, axis)
            y = y.reshape(-1) if np.ndim(a) <= 1 else y
            return _scalar(y.reshape(-1)[0]) if np.ndim(a) == 0 else y
        if x is None:
            raise MatlabError("Not enough input arguments.")
        bb = np.atleast_1d(np.asarray(b)).reshape(-1)
        aa = np.atleast_1d(np.asarray(a)).reshape(-1)
        if not aa.size or aa[0] == 0:
            raise MatlabError("First denominator filter coefficient must be "
                              "non-zero.")
        A, axis = self._along(x, dim)
        k = max(aa.size, bb.size) - 1
        z = None
        if zi is not None and _numel(zi):
            if _numel(zi) % max(k, 1) or (_numel(zi) // max(k, 1)
                                           != A.shape[1 - axis]):
                raise MatlabError("Initial conditions must be a vector of "
                                  "length max(length(a),length(b))-1.")
            z = np.asarray(zi).reshape(k, -1)
            z = z if axis == 0 else z.T
        elif nargout >= 2:
            z = np.zeros((k, A.shape[1]) if axis == 0 else (A.shape[0], k))
        if z is None:
            y = lfilter(bb, aa, A, axis=axis)
        else:
            y, zf = lfilter(bb, aa, A, axis=axis, zi=z)
        y = y.reshape(-1) if np.ndim(x) <= 1 else y
        y = _scalar(y.reshape(-1)[0]) if np.ndim(x) == 0 else y
        if nargout >= 2:
            zf = zf if axis == 0 else zf.T
            return y, (zf.reshape(-1, 1) if 1 in zf.shape else zf)
        return y

    def _iir(self, design, n, edges, options, nargout, *ripple):
        """butter, cheby1, cheby2, ellip: MATLAB's argument order."""
        from scipy import signal
        if len(options) > 2:
            raise too_many_inputs()
        wn = np.asarray(edges, float).reshape(-1)
        btype, analog = ("bandpass" if wn.size == 2 else "lowpass"), False
        for opt in options:
            word = str(opt).lower()
            if word == "s":
                analog = True
            elif word in ("low", "high", "bandpass", "stop", "bandstop"):
                btype = {"low": "lowpass", "high": "highpass",
                         "stop": "bandstop"}.get(word, word)
        # SciPy has no state-space output: [A,B,C,D] go through zpk2ss.
        output = "zpk" if nargout >= 3 else "ba"
        out = getattr(signal, design)(int(n), *ripple,
                                      wn if wn.size > 1 else float(wn[0]),
                                      btype=btype, analog=analog,
                                      output=output)
        if nargout >= 4:
            A, B, C, D = signal.zpk2ss(*out)
            return tuple(_normalise(np.real_if_close(np.atleast_2d(m)))
                         for m in (A, B, C, D))
        if output == "zpk":
            z, p, k = out
            return z.reshape(-1, 1), p.reshape(-1, 1), float(k)
        b, a = (np.real_if_close(np.asarray(c)) for c in out)
        return (b, a) if nargout >= 2 else b

    @_nargout
    def f_butter(self, n, wn, *options, nargout=1):
        return self._iir("butter", n, wn, options, nargout)

    @_nargout
    def f_cheby1(self, n, rp, wp, *options, nargout=1):
        return self._iir("cheby1", n, wp, options, nargout, float(rp))

    @_nargout
    def f_cheby2(self, n, rs, ws, *options, nargout=1):
        return self._iir("cheby2", n, ws, options, nargout, float(rs))

    @_nargout
    def f_ellip(self, n, rp, rs, wp, *options, nargout=1):
        return self._iir("ellip", n, wp, options, nargout, float(rp),
                         float(rs))

    @_nargout
    def f_freqz(self, b, a=None, n=None, *rest, nargout=1):
        """
        ``[h, w] = freqz(b, a, n)`` over [0, π) rad/sample, or
        ``[h, f] = freqz(b, a, n, fs)`` in Hz; ``n`` may be the frequencies
        themselves. With no outputs, magnitude over phase. A designfilt
        filter stands for ``b, a``: ``freqz(d, n, fs)``.
        """
        from scipy import signal

        from .lib_signal import DigitalFilter
        if isinstance(b, DigitalFilter):
            given = [v for v in (a, n, *rest) if v is not None]
            return self.f_freqz(*b.ba(), *given, nargout=nargout)
        a = 1 if a is None else a
        n = 512 if n is None else n
        whole = any(isinstance(r, str) and r.lower() == "whole"
                    for r in rest)
        numbers = [r for r in rest if not isinstance(r, str)]
        fs = float(_scalar_of(numbers[0])) if numbers else None
        grid = np.asarray(n, float).reshape(-1) if _numel(n) > 1 \
            else int(_scalar_of(n))
        w, h = signal.freqz(np.atleast_1d(np.asarray(b)).reshape(-1),
                            np.atleast_1d(np.asarray(a)).reshape(-1),
                            worN=grid, whole=whole,
                            fs=fs if fs else 2 * np.pi)
        if nargout == 0:
            figs = self.rt.figures
            figs.new()
            x = w if fs else w / np.pi
            label = "Frequency (Hz)" if fs else \
                "Normalized Frequency (×π rad/sample)"
            with np.errstate(divide="ignore"):
                magnitude = 20 * np.log10(np.abs(h))
            for k, (y, ylabel) in enumerate((
                    (magnitude, "Magnitude (dB)"),
                    (np.degrees(np.unwrap(np.angle(h))), "Phase (degrees)"))):
                figs.subplot(2, 1, (k + 1,))
                figs.collect(FigureSpec("xy", "", label, ylabel).add(x, y))
            figs.new()
            return None
        return (h.reshape(-1, 1), w.reshape(-1, 1))[:nargout] \
            if nargout >= 2 else h.reshape(-1, 1)

    @_nargout
    def f_findpeaks(self, y, *args, nargout=1):
        """
        Local maxima, the way MATLAB's findpeaks finds and filters them:
        a plateau counts once (at its left edge), the ends never count,
        then MinPeakHeight, Threshold, MinPeakProminence, MinPeakDistance,
        SortStr and NPeaks, in that order.
        """
        rest = list(args)
        data = np.asarray(y, float)
        if data.ndim > 2 or (data.ndim == 2 and min(data.shape) > 1):
            raise MatlabError("Expected Y to be a vector.")
        flat = data.reshape(-1)
        x = np.arange(1.0, flat.size + 1)
        if rest and not isinstance(rest[0], str):
            given = rest.pop(0)
            if _numel(given) == 1:                 # findpeaks(y, Fs)
                x = np.arange(flat.size) / float(_scalar_of(given))
            else:
                x = np.asarray(given, float).reshape(-1)
        if len(rest) % 2:
            raise MatlabError("findpeaks options come in name-value pairs.")
        opts = {str(rest[k]).lower(): rest[k + 1]
                for k in range(0, len(rest), 2)}
        known = ("minpeakheight", "threshold", "minpeakprominence",
                 "minpeakdistance", "sortstr", "npeaks")
        for given in (str(rest[k]) for k in range(0, len(rest), 2)):
            if given.lower() in ("minpeakwidth", "maxpeakwidth",
                                 "widthreference", "annotate"):
                raise MatlabError(f"findpeaks: the '{given}' option is not "
                                  f"supported in Evans yet.")
            if given.lower() not in known:
                raise MatlabError(f"'{given}' is not a recognized parameter "
                                  f"of findpeaks.")

        def opt(name, default):
            value = opts.get(name.lower())
            return default if value is None or (
                not isinstance(value, str) and _numel(value) == 0) else value

        padded = np.concatenate([[np.nan], flat, [np.nan]])
        index = np.arange(padded.size)
        finite = ~np.isnan(padded)
        keep = np.concatenate([[True], (padded[:-1] != padded[1:])
                               & (finite[:-1] | finite[1:])])
        index = index[keep]
        with np.errstate(invalid="ignore"):
            slope = np.sign(np.diff(padded[index]))
            peaks = index[1 + np.nonzero(np.diff(slope) < 0)[0]] - 1
        peaks = peaks[flat[peaks] > float(opt("MinPeakHeight", -np.inf))]
        threshold = float(opt("Threshold", 0.0))
        if threshold > 0 and peaks.size:
            base = np.maximum(flat[peaks - 1], flat[peaks + 1])
            peaks = peaks[flat[peaks] - base >= threshold]
        prominence = None
        if peaks.size and (nargout >= 4 or "minpeakprominence" in opts):
            from scipy.signal import peak_prominences
            prominence = peak_prominences(flat, peaks)[0]
            keep = prominence >= float(opt("MinPeakProminence", 0.0))
            peaks, prominence = peaks[keep], prominence[keep]
        distance = float(opt("MinPeakDistance", 0.0))
        if distance > 0 and peaks.size > 1:
            locs = x[peaks]
            delete = np.zeros(peaks.size, bool)
            for i in np.argsort(-flat[peaks], kind="stable"):
                if not delete[i]:
                    delete |= (locs >= locs[i] - distance) & (
                        locs <= locs[i] + distance)
                    delete[i] = False
            if prominence is not None:
                prominence = prominence[~delete]
            peaks = peaks[~delete]
        order = np.arange(peaks.size)
        sort = str(opt("SortStr", "none")).lower()
        if sort.startswith("desc"):
            order = np.argsort(-flat[peaks], kind="stable")
        elif sort.startswith("asc"):
            order = np.argsort(flat[peaks], kind="stable")
        npeaks = opt("NPeaks", None)
        if npeaks is not None:
            order = order[:int(_scalar_of(npeaks))]
        peaks = peaks[order]
        pks, locs = flat[peaks], x[peaks]
        if nargout == 0:
            spec = FigureSpec("xy").add(x, flat)
            spec.add(locs, pks, style="scatter")
            self.rt.figures.collect(spec)
            return None
        outputs = [pks, locs]
        if nargout >= 3:
            from scipy.signal import peak_widths
            widths = peak_widths(flat, peaks, rel_height=0.5)
            left = np.interp(widths[2], np.arange(flat.size), x)
            right = np.interp(widths[3], np.arange(flat.size), x)
            outputs.append(right - left)
            outputs.append(prominence[order] if prominence is not None
                           else np.zeros(peaks.size))
        column = data.ndim == 2 and data.shape[0] > 1
        outputs = [v.reshape(-1, 1) if column else v for v in outputs]
        return tuple(outputs[:nargout]) if nargout >= 2 else outputs[0]

    # ── differential equations and optimisation ─────────────────

    def f_odeset(self, *pairs):
        if pairs and isinstance(pairs[0], Mapping):
            out = Struct(pairs[0])
            pairs = pairs[1:]
        else:
            out = Struct()
        for k in range(0, len(pairs) - 1, 2):
            out[str(pairs[k])] = pairs[k + 1]
        return out

    f_optimset = f_odeset

    @staticmethod
    def _option(options, name, default):
        if isinstance(options, Mapping):
            for key, value in options.items():
                if key.lower() == name.lower() and _numel(value):
                    return value
        return default

    def _ode(self, solver, method, refine, f, tspan, y0, options, nargout,
             params=()):
        """
        Solve ``y' = M(t, y) \\ f(t, y)`` with scipy's solver of the same
        family.

        With a two-element ``tspan`` the output is the solver's own steps,
        each refined with interpolated points (four for ode45, as MATLAB's
        Refine does); with more, the solution at exactly those times.
        ``Events`` stop or mark the solution, ``Mass`` is divided out of the
        right-hand side and ``Jacobian`` goes to the stiff solvers.
        """
        from scipy.integrate import solve_ivp
        ts = np.asarray(tspan, float).reshape(-1)
        if ts.size < 2:
            raise MatlabError("The time span must have at least two "
                              "elements.")
        start = np.asarray(y0).reshape(-1)
        start = start.astype(complex if np.iscomplexobj(start) else float)
        n = start.size

        def state_of(y):
            return _scalar(y[0]) if n == 1 else y.reshape(-1, 1).copy()

        mass = self._option(options, "Mass", None)
        mass_fn = mass is not None and not isinstance(mass, np.ndarray) \
            and not np.isscalar(mass)
        state_dep = str(self._option(options, "StateDependence",
                                     "weak")).lower()

        def mass_at(t, y):
            if not mass_fn:
                m = np.asarray(mass, float)
            else:
                args = (float(t),) if state_dep == "none" \
                    else (float(t), state_of(y))
                m = np.asarray(self.rt.call(mass, args, nargout=1), float)
            m = np.atleast_2d(m)
            if m.shape != (n, n):
                raise MatlabError(
                    f"{solver}: the mass matrix must be {n}-by-{n}, the "
                    f"size of y0 squared.")
            if np.linalg.matrix_rank(m) < n:
                raise MatlabError(
                    f"{solver}: the mass matrix is singular, which makes "
                    f"the problem a differential-algebraic equation. "
                    f"Evans does not solve DAEs.")
            return m

        if mass is not None:
            mass_at(ts[0], start)        # a singular M stops before solving

        def rhs(t, y):
            out = self.rt.call(f, (float(t), state_of(y), *params),
                              nargout=1)
            out = np.asarray(out, dtype=y.dtype).reshape(-1)
            if mass is not None:
                out = np.linalg.solve(mass_at(t, y), out)
            return out

        kwargs = {"rtol": float(_scalar_of(self._option(options, "RelTol",
                                                          1e-3))),
                  "atol": np.asarray(self._option(options, "AbsTol", 1e-6),
                                     float).reshape(-1)}
        if kwargs["atol"].size == 1:
            kwargs["atol"] = float(kwargs["atol"][0])
        if isinstance(options, Mapping):
            used = {"reltol", "abstol", "maxstep", "initialstep", "events",
                    "mass", "jacobian", "statedependence", "masssingular"}
            for key, value in options.items():
                if key.lower() not in used and _numel(value):
                    print(f"Warning: {solver} ignores the '{key}' option: "
                          f"Evans does not support it yet.")
        for name, key in (("MaxStep", "max_step"),
                          ("InitialStep", "first_step")):
            value = self._option(options, name, None)
            if value is not None:
                kwargs[key] = float(_scalar_of(value))

        # MATLAB's default, a tenth of the interval: without it a short
        # pulse in an input is stepped over.
        if "max_step" not in kwargs and ts[-1] != ts[0] \
                and np.isfinite(ts[-1] - ts[0]):
            kwargs["max_step"] = 0.1 * abs(float(ts[-1] - ts[0]))

        jac = self._option(options, "Jacobian", None)
        if jac is not None and method in ("BDF", "Radau"):
            if isinstance(jac, np.ndarray) or np.isscalar(jac):
                const = np.atleast_2d(np.asarray(jac, float))

                def jac_at(t, y):
                    return const
            else:
                def jac_at(t, y):
                    out = self.rt.call(jac, (float(t), state_of(y)),
                                       nargout=1)
                    return np.atleast_2d(np.asarray(out, float))

            def jacobian(t, y):
                j = jac_at(t, y)
                if j.shape != (n, n):
                    raise MatlabError(f"{solver}: the Jacobian must be "
                                      f"{n}-by-{n}.")
                if mass is not None:
                    j = np.linalg.solve(mass_at(t, y), j)
                return j
            kwargs["jac"] = jacobian

        events = self._option(options, "Events", None)
        event_fns = []
        if events is not None:
            def call_events(t, y):
                out = self.rt.call(events, (float(t), state_of(y)),
                                   nargout=3)
                return tuple(np.atleast_1d(np.asarray(o, float)).reshape(-1)
                             for o in out)
            value0, terminal, direction = call_events(ts[0], start)
            if not (terminal.size == direction.size == value0.size):
                raise MatlabError(
                    f"{solver}: the Events function must return value, "
                    f"isterminal and direction of the same length.")
            cache = {}

            def make(k):
                def event(t, y):
                    key = (t, y.tobytes())
                    if key not in cache:
                        cache.clear()
                        cache[key] = call_events(t, y)[0]
                    return cache[key][k]
                event.terminal = bool(terminal[k])
                event.direction = float(np.sign(direction[k]))
                return event
            event_fns = [make(k) for k in range(value0.size)]
            kwargs["events"] = event_fns
        sol = solve_ivp(rhs, (ts[0], ts[-1]), start, method=method,
                        dense_output=True, **kwargs)
        if sol.status < 0:
            print(f"Warning: {solver}: {sol.message}")
        stopped = sol.status == 1
        sign = 1.0 if ts[-1] >= ts[0] else -1.0
        if ts.size > 2:
            t = ts
            if stopped:
                t = np.append(ts[(ts - sol.t[-1]) * sign < 0], sol.t[-1])
        else:
            steps = sol.t
            fractions = np.arange(1, refine + 1) / refine
            t = np.concatenate([steps[:1], (steps[:-1, None] + np.diff(
                steps)[:, None] * fractions).reshape(-1)])
        Y = sol.sol(t) if t.size else np.zeros((n, 0))
        if ts.size == 2:
            Y[:, ::refine] = sol.y          # the steps themselves, exactly
        Y = np.real_if_close(Y)
        te = np.zeros((0, 0))
        ye = np.zeros((0, 0))
        ie = np.zeros((0, 0))
        if event_fns:
            hits = [(tk, yk, k + 1) for k, (tl, yl) in enumerate(
                zip(sol.t_events, sol.y_events, strict=False)) for tk, yk in zip(tl, yl, strict=False)]
            hits.sort(key=lambda h: sign * h[0])
            if hits:
                te = np.array([h[0] for h in hits]).reshape(-1, 1)
                ye = np.array([h[1] for h in hits]).reshape(-1, n)
                ie = np.array([float(h[2]) for h in hits]).reshape(-1, 1)
        if nargout == 0:
            spec = FigureSpec("xy", "", "t", "y")
            for row in Y:
                spec.add(t, np.real(row))
            self.rt.figures.collect(spec)
            return None
        if nargout == 1:
            out = Struct(solver=solver, x=sol.t,
                         y=_normalise(np.asarray(sol.y)))
            if event_fns:
                out["xe"] = te.reshape(1, -1) if te.size else te
                out["ye"] = ye.T if ye.size else ye
                out["ie"] = ie.reshape(1, -1) if ie.size else ie
            return out
        outputs = (t.reshape(-1, 1), Y.T, te, ye, ie)
        return outputs[:nargout]

    @_nargout
    def f_ode45(self, f, tspan, y0, options=None, *params, nargout=1):
        return self._ode("ode45", "RK45", 4, f, tspan, y0, options, nargout,
                         params)

    @_nargout
    def f_ode23(self, f, tspan, y0, options=None, *params, nargout=1):
        return self._ode("ode23", "RK23", 1, f, tspan, y0, options, nargout,
                         params)

    @_nargout
    def f_ode15s(self, f, tspan, y0, options=None, *params, nargout=1):
        return self._ode("ode15s", "BDF", 1, f, tspan, y0, options, nargout,
                         params)

    @_nargout
    def f_ode23s(self, f, tspan, y0, options=None, *params, nargout=1):
        return self._ode("ode23s", "Radau", 1, f, tspan, y0, options,
                         nargout, params)

    def _scalar_fn(self, f):
        def g(x):
            out = self.rt.call(f, (_scalar(x),), nargout=1)
            return _objective_value(out)
        return g

    @_nargout
    def f_fzero(self, f, x0, options=None, nargout=1):
        """
        A root of ``f``: in the bracket ``[a b]``, or near ``x0`` — found
        by widening an interval around it by √2 each step until the sign
        changes, then Brent's method.
        """
        f = _function_arg(self.rt, f)
        tol = float(_scalar_of(self._option(
            options, "TolX", self._option(options, "StepTolerance",
                                          np.finfo(float).eps))))
        display = str(self._option(options, "Display", "notify")).lower()
        count = 0

        def g(x):
            nonlocal count
            count += 1
            out = self.rt.call(f, (_scalar(x),), nargout=1)
            if _numel(out) != 1:
                raise MatlabError("The function must return a scalar value; "
                                  f"it returned {_numel(out)} values.")
            v = complex(_scalar_of(out))
            return v.real if v.imag == 0 else v

        def finish(x, fx, flag, msg, intervals=0, iters=0):
            if display in ("final", "iter") or (
                    flag != 1 and display not in ("off", "none")):
                print(msg)
            out = (_scalar(x), _scalar(fx), flag,
                   Struct(intervaliterations=intervals, iterations=iters,
                          funcCount=count,
                          algorithm="bisection, interpolation",
                          message=msg))
            return out[:nargout] if nargout >= 2 else out[0]

        def search_failed(y, fy, intervals):
            shown = (f"{fy:.6g}" if isinstance(fy, complex) else
                     "NaN" if math.isnan(fy) else
                     "Inf" if fy > 0 else "-Inf")
            if not math.isfinite(y):
                flag, msg = -6, ("fzero: found no change of sign. The function "
                                 "may have no zero.")
            elif isinstance(fy, complex):
                flag, msg = -4, (f"fzero: the function became complex at x = "
                                 f"{y:.6g}, before a change of sign. Try "
                                 "another start.")
            else:
                flag, msg = -3, ("fzero: found no change of sign before the "
                                 f"function became {shown}, at x = {y:.6g}. "
                                 "Try another start.")
            return finish(math.nan, math.nan, flag, msg, intervals)

        def bad(v):
            return isinstance(v, complex) or not math.isfinite(v)

        start = np.asarray(x0, float).reshape(-1)
        intervals = 0
        if start.size >= 2:
            a, b = float(start[0]), float(start[1])
            fa, fb = g(a), g(b)
            if bad(fa) or bad(fb):
                raise MatlabError("Function values at interval endpoints "
                                  "must be finite and real.")
            if (fa > 0) == (fb > 0) and fa != 0 and fb != 0:
                raise MatlabError("The function values at the interval "
                                  "endpoints must differ in sign.")
        else:
            x = float(start[0])
            fx = g(x)
            if fx == 0:
                return finish(x, fx, 1, "Zero find terminated.")
            if bad(fx):
                raise MatlabError("Function value at starting guess must "
                                  "be finite and real.")
            dx = x / 50 if x else 1 / 50
            a = b = x
            fa = fb = fx
            while (fa > 0) == (fb > 0):
                intervals += 1
                dx *= math.sqrt(2)
                a = x - dx
                fa = g(a)
                if bad(fa) or not math.isfinite(a):
                    return search_failed(a, fa, intervals)
                if (fa > 0) != (fb > 0):
                    break
                b = x + dx
                fb = g(b)
                if bad(fb) or not math.isfinite(b):
                    return search_failed(b, fb, intervals)
        if fa == 0:
            return finish(a, fa, 1, "Zero find terminated.", intervals)
        if fb == 0:
            return finish(b, fb, 1, "Zero find terminated.", intervals)
        save = (a, b, abs(fa), abs(fb))
        # Brent's method, as in MATLAB's fzero (Forsythe, Malcolm & Moler).
        iters = 0
        c, fc, d, e = a, fb, b - a, b - a
        while fb != 0 and a != b:
            if (fb > 0) == (fc > 0):
                c, fc = a, fa
                d = e = b - a
            if abs(fc) < abs(fb):
                a, b, c = b, c, b
                fa, fb, fc = fb, fc, fb
            m = 0.5 * (c - b)
            toler = 2.0 * tol * max(abs(b), 1.0)
            if abs(m) <= toler or fb == 0:
                break
            if abs(e) < toler or abs(fa) <= abs(fb):
                d = e = m
            else:
                s = fb / fa
                if a == c:
                    p, q = 2.0 * m * s, 1.0 - s
                else:
                    q, r = fa / fc, fb / fc
                    p = s * (2.0 * m * q * (q - r) - (b - a) * (r - 1.0))
                    q = (q - 1.0) * (r - 1.0) * (s - 1.0)
                if p > 0:
                    q = -q
                else:
                    p = -p
                if 2.0 * p < 3.0 * m * q - abs(toler * q) and \
                        p < abs(0.5 * e * q):
                    e, d = d, p / q
                else:
                    d = e = m
            a, fa = b, fb
            if abs(d) > toler:
                b += d
            elif b > c:
                b -= toler
            else:
                b += toler
            fb = g(b)
            iters += 1
            if bad(fb) and not (isinstance(fb, float) and math.isinf(fb)):
                return finish(b, fb, -3 if not isinstance(fb, complex)
                              else -4,
                              "fzero: the function became NaN or complex at "
                              f"x = {b:.6g}.", intervals, iters)
        if abs(fb) <= max(save[2], save[3]):
            return finish(b, fb, 1, f"Zero found in the interval "
                          f"[{save[0]:g}, {save[1]:g}]", intervals, iters)
        return finish(b, fb, -5, (
            f"The function changes sign between {save[0]:g} and "
            f"{save[1]:g}, but it grows there instead of passing through "
            "zero. It probably jumps to infinity."),
            intervals, iters)

    @_nargout
    def f_fminsearch(self, f, x0, options=None, *_, nargout=1):
        """
        Nelder–Mead from ``x0``: scipy's, which starts from the same
        simplex MATLAB's does (5% steps, 0.00025 for zero components) and
        stops on the same TolX / TolFun tests.
        """
        from scipy.optimize import minimize
        f = _function_arg(self.rt, f)
        start = np.asarray(x0, float)
        shape = start.shape

        def shaped(v):
            return _scalar(v[0]) if v.size == 1 else v.reshape(shape).copy()

        def g(v):
            return _objective_value(self.rt.call(f, (shaped(v),), nargout=1))

        watch, tell, step = None, None, itertools.count()
        for name in ("PlotFcns", "PlotFcn", "OutputFcn"):
            given = self._option(options, name, None)
            if given is not None and _numel(given):
                watch = _function_arg(self.rt, given)
        if watch is not None:
            def tell(v, state="iter"):
                values = Struct(iteration=next(step), fval=g(v),
                                funccount=0, procedure="")
                self.rt.call(watch, (shaped(v), values, state), nargout=1)

            tell(start.reshape(-1), "init")

        n = start.size
        limit = 200 * n
        res = minimize(g, start.reshape(-1), method="Nelder-Mead",
                       callback=tell, options={
            "xatol": float(self._option(options, "TolX", 1e-4)),
            "fatol": float(self._option(options, "TolFun", 1e-4)),
            "maxiter": int(self._option(options, "MaxIter", limit)),
            "maxfev": int(self._option(options, "MaxFunEvals", limit))})
        if watch is not None:
            tell(res.x, "done")
        x = res.x.reshape(shape) if n > 1 else _scalar(res.x[0])
        out = (x, float(res.fun), 1 if res.success else 0,
               Struct(iterations=int(res.nit), funcCount=int(res.nfev),
                      algorithm="Nelder-Mead simplex direct search"))
        return out[:nargout] if nargout >= 2 else out[0]

    @_nargout
    def f_fminbnd(self, f, a, b, options=None, nargout=1):
        from scipy.optimize import minimize_scalar
        f = _function_arg(self.rt, f)
        res = minimize_scalar(self._scalar_fn(f), method="bounded",
                              bounds=(float(a), float(b)), options={
                                  "xatol": float(self._option(
                                      options, "TolX", 1e-4))})
        out = (_scalar(res.x), float(res.fun), 1 if res.success else 0)
        return out[:nargout] if nargout >= 2 else out[0]

    # ── audio ───────────────────────────────────────────────────

    def _audio_path(self, filename) -> str:
        path = self.rt.locate(filename)
        if not os.path.isfile(path):
            raise MatlabError(f"The filename specified was not found in the "
                              f"MATLAB path: {_as_text(filename)}")
        return path

    @_nargout
    def f_audioread(self, filename, *args, nargout=1):
        """``[y, fs] = audioread(file[, [start stop]][, 'native'])``."""
        path = self._audio_path(filename)
        native = any(isinstance(a, str) and a.lower() == "native"
                     for a in args)
        y, fs, info = _read_audio(path, native)
        span = next((a for a in args if not isinstance(a, str)), None)
        if span is not None and _numel(span):
            lo, hi = np.asarray(span, float).reshape(-1)[:2]
            hi = y.shape[0] if math.isinf(hi) else int(hi)
            y = y[int(lo) - 1:hi]
        return (y, fs)[:nargout] if nargout >= 2 else y

    def f_audiowrite(self, filename, y, fs, *options):
        path = self.rt.resolve(filename)
        opts = {str(options[k]).lower(): options[k + 1]
                for k in range(0, len(options) - 1, 2)}
        bits = int(_scalar_of(opts.get("bitspersample", 16)))
        data = np.real(np.asarray(y))
        data = data.reshape(-1, 1) if data.ndim <= 1 else data
        folder = os.path.dirname(path)
        if folder:
            os.makedirs(folder, exist_ok=True)
        _write_audio(path, data, int(round(float(_scalar_of(fs)))), bits)

    def f_audioinfo(self, filename):
        path = self._audio_path(filename)
        info = _audio_info(path)
        frames, rate = info["frames"], info["rate"]
        out = Struct(Filename=path, CompressionMethod="Uncompressed",
                     NumChannels=info["channels"], SampleRate=rate,
                     TotalSamples=frames, Duration=frames / rate,
                     Title=np.zeros((0, 0)), Comment=np.zeros((0, 0)),
                     Artist=np.zeros((0, 0)),
                     BitsPerSample=info["bits"])
        return out

    def _play(self, y, fs) -> None:
        data = np.real(np.asarray(y, dtype=complex if np.iscomplexobj(y)
                                  else float))
        data = data.reshape(-1, 1) if data.ndim <= 1 else data
        if data.shape[1] > 2 and data.shape[0] <= 2:
            data = data.T                     # one row per channel
        data = np.clip(np.nan_to_num(data), -1.0, 1.0)
        if not _play(data, float(_scalar_of(fs))) and not self.rt._quiet:
            self.rt._quiet = True
            print("Warning: No audio output is available; sound() and "
                  "soundsc() will be silent.")

    def f_sound(self, y, fs=8192, *_):
        self._play(y, fs)

    def f_soundsc(self, y, fs=8192, *_):
        a = np.real(np.asarray(y, dtype=complex if np.iscomplexobj(y)
                               else float))
        peak = float(np.max(np.abs(a))) if a.size else 0.0
        self._play(a / peak if peak else a, fs)

    # ── workspace files ─────────────────────────────────────────

    def f_save(self, *args):

        words = [_as_text(a) for a in args]
        flags = {w.lower() for w in words if w.startswith("-")}
        names = [w for w in words if not w.startswith("-")]
        path = self.rt.resolve(names[0] if names else "matlab.mat")
        ascii_ = "-ascii" in flags
        if not os.path.splitext(path)[1] and not ascii_:
            path += ".mat"
        # Inside a function, save sees the function's variables.
        scope, inside = self._caller_scope()
        if inside:
            workspace = {
                user_name(k): v for k, v in scope.items()
                if not k.startswith("_") and k not in ("nargin", "nargout")
                and v is not None and (_is_number(v) or isinstance(
                    v, (str, np.ndarray, Struct, StructArray, Cell,
                        CharMatrix)))}
            unsaveable = {
                user_name(k): v for k, v in scope.items()
                if not k.startswith("_") and k not in ("nargin", "nargout")
                and user_name(k) not in workspace and v is not None}
        else:
            workspace = self.rt.workspace()
            base = self.rt.base
            unsaveable = {
                user_name(k): v for k, v in self.rt.ns.items()
                if not k.startswith("_") and user_name(k) not in workspace
                and v is not base.get(k, object())}
        chosen: dict[str, Any] = {}
        skipped: dict[str, Any] = {}
        patterns = names[1:] or ["*"]
        if "-struct" in flags:
            # save(file, '-struct', 's'): the fields of s, as variables.
            holder = workspace.get(names[1]) if len(names) > 1 else None
            if not isinstance(holder, Struct):
                raise MatlabError("The argument to -struct must be the name "
                                  "of a scalar structure variable.")
            workspace = dict(holder)
            unsaveable = {}
            patterns = names[2:] or ["*"]
        for pattern in patterns:
            hits = [k for k in workspace if fnmatch.fnmatchcase(k, pattern)]
            bad = [k for k in unsaveable if fnmatch.fnmatchcase(k, pattern)]
            if not hits and not bad and not any(c in pattern for c in "*?["):
                raise MatlabError(f"Variable '{pattern}' not found.")
            if bad and not hits and len(patterns) == 1                     and not any(c in pattern for c in "*?["):
                # One variable asked for by name, and it cannot be written.
                raise MatlabError(
                    f"Cannot save variable '{pattern}': Evans cannot "
                    f"write a value of class "
                    f"'{self.f_class(unsaveable[pattern])}' to a MAT-file.")
            chosen.update((k, workspace[k]) for k in hits)
            skipped.update((k, unsaveable[k]) for k in bad)
        for k, v in skipped.items():
            if getattr(v, "_ml_function", False)                     and getattr(v, "__name__", None) == k:
                continue                    # a function defined in a script
            print(f"Warning: Variable '{k}' of class '{self.f_class(v)}' "
                  f"was not saved: Evans cannot write a value of this "
                  f"class to a MAT-file.")
        if ascii_:
            rows = [np.atleast_2d(np.asarray(v, float)) for v in
                    chosen.values()]
            with replacing(path) as part, open(part, "wb") as out:
                np.savetxt(out, np.vstack(rows) if rows else np.zeros((0, 0)),
                           fmt="%.7e", delimiter="   ")
            return None
        from . import matfile73
        if "-v7.3" in flags or ("-append" in flags
                                and matfile73.is_v73(path)):
            if "-append" in flags and matfile73.is_v73(path):
                old, skipped = matfile73.load(path, objects=False)
                _refuse_append(path, skipped, chosen)
                chosen = {**old, **chosen}
            matfile73.save(path, chosen)
            return None
        data = {k: _to_mat(v) for k, v in chosen.items()}
        if "-append" in flags and os.path.isfile(path):
            old, skipped = _read_mat5(path, objects=False)
            _refuse_append(path, skipped, chosen)
            if _old_mat_file(path):
                old = {k: _to_mat(_struct_cells(_from_mat(v)))
                       for k, v in old.items()}
            data = {**old, **data}
        _write_mat5(path, data)
        return None

    @_nargout
    def f_load(self, filename="matlab.mat", *names, nargout=0):

        path = self.rt.locate(filename, ".mat")
        if not os.path.isfile(path):
            raise MatlabError(f"Unable to find file or directory "
                              f"'{_as_text(filename)}'.")
        from . import matfile73
        skipped = []
        if path.lower().endswith(".mat") and matfile73.is_v73(path):
            values, skipped = matfile73.load(path)
        elif path.lower().endswith(".mat"):
            values, skipped = _read_mat5(path)
            values = {k: _from_mat(v) for k, v in values.items()}
            if _old_mat_file(path):
                values = {k: _struct_cells(v) for k, v in values.items()}
        else:                                  # a text file of numbers
            try:
                matrix = _normalise(np.loadtxt(path, ndmin=2))
            except ValueError:
                raise MatlabError(
                    f"Unable to read file '{_as_text(filename)}'. Input must "
                    f"be a MAT-file or an ASCII file containing numeric data "
                    f"with same number of columns in each row.",
                    "MATLAB:load:unableToReadAsciiFile") from None
            if nargout > 0:
                return matrix
            stem = re.sub(r"\W", "_", os.path.splitext(
                os.path.basename(path))[0])
            values = {stem: matrix}
        patterns = [n for n in map(_as_text, names) if not n.startswith("-")]
        if patterns:
            values = {k: v for k, v in values.items()
                      if any(fnmatch.fnmatchcase(k, p) for p in patterns)}
        for warning in skipped:
            if not patterns or any(
                    fnmatch.fnmatchcase(_skipped_variable(warning), p)
                    for p in patterns):
                print("Warning: " + warning)
        if nargout:                 # -1: from inside a function
            return Struct(values)
        self.rt.ns.update({_ns_key(k): v for k, v in values.items()})
        return None

    # ── systems ─────────────────────────────────────────────────

    @_lti_options("tf")
    def f_tf(self, *args):
        _no_empty_model("tf", args)
        try:
            if len(args) >= 2 and not isinstance(args[0], str):
                (num, den, *rest), dt = _lti_args("tf", args)
                if isinstance(num, Cell) or isinstance(den, Cell):
                    return _cell_tf(num, den, rest[0] if rest else dt)
                return api.tf(_poly_arg(num), _poly_arg(den),
                              rest[0] if rest else dt)
            if len(args) == 1 and _is_lti(args[0]):
                return _to_tf(args[0])
            if len(args) == 1 and not isinstance(args[0], str):
                return ctl.tf(_static_gain("tf", args[0]))
            return api.tf(*args)
        except ValueError as exc:
            if _conversion_kind(exc) is not None:
                raise
            raise MatlabError(str(exc)) from None

    @_lti_options("zpk")
    def f_zpk(self, *args):
        _no_empty_model("zpk", args)
        if args and isinstance(args[0], str) and args[0] in ("s", "z") \
                and len(args) <= 2 \
                and not any(isinstance(a, str) for a in args[1:]):
            return api.tf(*args)    # zpk('s'), zpk('z', Ts): the variable
        (z, *rest), dt = _lti_args("zpk", args)
        if _is_lti(z) and not rest:
            return _to_tf(z) if isinstance(z, ctl.StateSpace) else z
        if len(rest) < 2:
            raise MatlabError("zpk needs zeros, poles and a gain: "
                              "zpk(z, p, k) or zpk(z, p, k, Ts).")
        p, k = rest[0], rest[1]
        return api.zpk(np.atleast_1d(np.asarray(z, complex)).reshape(-1),
                       np.atleast_1d(np.asarray(p, complex)).reshape(-1),
                       float(k), rest[2] if len(rest) > 2 else dt)

    @_lti_options("ss")
    def f_ss(self, *args):
        _no_empty_model("ss", args)
        positional, dt = _lti_args("ss", args)
        if dt is not None and len(positional) == 4:
            positional.append(dt)
        if len(positional) > 5:
            raise too_many_inputs()
        if len(positional) == 1 and not _is_lti(positional[0]):
            return _static_gain("ss", positional[0])
        if len(positional) >= 4 and all(
                not _is_lti(p) and np.size(p) == 0 for p in positional[:3]):
            # ss([],[],[],D): no states, y = D*u
            gain = _static_gain("ss", positional[3])
            if len(positional) > 4:
                gain = ctl.ss(gain.A, gain.B, gain.C, gain.D,
                              api._sample_time(positional[4]))
            return gain
        if len(positional) in (2, 3) and not any(
                _is_lti(p) for p in positional) and (
                _as2d(np.asarray(positional[0], dtype=float)).shape[0]
                == _as2d(np.asarray(positional[0], dtype=float)).shape[1]):
            raise MatlabError("ss: use ss(A,B,C,D) with all four matrices "
                              "(or ss(D) for a static gain).")
        if len(positional) >= 4:
            positional = _expand_scalar_d(positional)
        try:
            return api.ss(*positional)
        except api._ss.StateSpaceError as exc:
            raise MatlabError(str(exc)) from None

    @_nargout
    def f_tfdata(self, sys, form=None, nargout=1):
        _need_lti(self, "tfdata", sys)
        G = _to_tf(sys)
        ny, nu = G.noutputs, G.ninputs
        if form == "v" and (ny, nu) != (1, 1):
            raise MatlabError("tfdata: the 'v' option is only for a "
                              "single-input, single-output model.")

        def padded(i, j):
            # MATLAB pads the shorter of the two with leading zeros.
            num, den = (np.asarray(p[i][j], float) for p in (G.num, G.den))
            n = max(len(num), len(den))
            return tuple(np.concatenate([np.zeros(n - len(p)), p])
                         for p in (num, den))

        if form == "v":
            out = padded(0, 0)
        else:
            parts = [[padded(i, j) for j in range(nu)] for i in range(ny)]
            out = tuple(
                Cell([parts[i][j][k] for j in range(nu) for i in range(ny)],
                     rows=ny) for k in (0, 1))
        if nargout >= 3:
            out = (*out, _lti_property(G, "Ts"))
        return out[:max(nargout, 1)] if nargout >= 2 else out[0]

    @_nargout
    def f_zpkdata(self, sys, form=None, nargout=1):
        if self._is_mimo(sys):
            if form == "v":
                raise MatlabError("zpkdata: 'v' is for a model with one input "
                                  "and one output. Leave it out for cell "
                                  "arrays.")
            from ..core.statespace import minimal
            parts = [[minimal(sys[i, j]) if isinstance(sys, ctl.StateSpace)
                      else sys[i, j] for j in range(sys.ninputs)]
                     for i in range(sys.noutputs)]
            # Cells keep their items column by column.
            across = [g for column in zip(*parts, strict=True) for g in column]
            out = (*(Cell([np.asarray(f(g)).reshape(-1, 1) for g in across],
                          rows=sys.noutputs) for f in (api.zero, api.pole)),
                   np.array([[float(np.real(_zpk_gain(g))) for g in row]
                             for row in parts]), _lti_property(sys, "Ts"))
            return out[:nargout] if nargout >= 2 else out[0]
        z, p = api.zero(sys), api.pole(sys)
        k = _zpk_gain(sys)
        out = (z.reshape(-1, 1), p.reshape(-1, 1), k)
        if form != "v":
            out = (Cell([out[0]]), Cell([out[1]]), k)
        out = (*out, _lti_property(sys, "Ts"))
        return out[:nargout] if nargout >= 2 else out[0]

    @_nargout
    def f_ssdata(self, sys, nargout=1):
        _need_lti(self, "ssdata", sys)
        S = to_ss(sys)
        out = (np.asarray(S.A), np.asarray(S.B), np.asarray(S.C),
               np.asarray(S.D), _lti_property(sys, "Ts"))
        return tuple(_normalise(m) for m in out[:nargout]) if nargout >= 2 \
            else out[0]

    def f_allmargin(self, sys):
        """``allmargin(sys)``: a struct, as MATLAB returns."""
        _need_lti(self, "allmargin", sys)
        return Struct(api.allmargin(sys))

    def f_evalfr(self, sys, x):
        _need_lti(self, "evalfr", sys)
        if sys.ninputs * sys.noutputs != 1:
            # MIMO: the ny x nu complex matrix at the one point.
            x = complex(_scalar_of(x))
            with np.errstate(all="ignore"):
                m = np.asarray(sys(x), dtype=complex).reshape(
                    sys.noutputs, sys.ninputs)
            return _nd(np.real_if_close(m) if not m.imag.any() else m)
        v = complex(sys(x))
        if math.isnan(v.imag) and math.isinf(v.real):
            return v.real                    # a pole: Inf, not Inf - NaNi
        return _scalar(v.real if v.imag == 0 else v)

    def f_get(self, sys, name=None):
        """``get(G, 'Ts')``: a property of a model."""
        from .lib_sim import SimulationOutput
        if isinstance(sys, SimulationOutput):
            return sys if name is None else sys.get(name)
        if not _is_lti(sys):
            if lib_handles.is_graphics(sys) or isinstance(sys, Cell) \
                    or _is_number(sys) or isinstance(sys, np.ndarray):
                return lib_handles.get_property(self.rt, sys, name)
            raise MatlabError("get: Evans reads the properties of models "
                              "(tf, zpk, ss) and of graphics handles.")
        if name is None:
            fields = Struct()
            for key in _lti_property_names(sys):
                fields[key] = _lti_property(sys, key)
            return fields
        key = _as_text(name)
        found = _lti_property(sys, _lti_canonical(key))
        if found is _MISSING:
            raise MatlabError(f"Invalid property name '{key}' for a "
                              f"{self.f_class(sys)} model.")
        return found

    @_nargout
    def f_set(self, sys, *pairs, nargout=0):
        """``H = set(G, 'Ts', 0.1)``: a model with properties changed."""
        if not _is_lti(sys):
            if lib_handles.is_graphics(sys) or isinstance(sys, Cell) \
                    or _is_number(sys) or isinstance(sys, np.ndarray):
                return lib_handles.set_properties(self.rt, sys, pairs)
            raise MatlabError("set: Evans sets the properties of models "
                              "(tf, zpk, ss) and of graphics handles.")
        if not pairs or len(pairs) % 2:
            raise MatlabError("set: properties come in name-value pairs.")
        for name, value in zip(pairs[::2], pairs[1::2], strict=False):
            sys = _lti_set(sys, _as_text(name), value)
        # No output: MATLAB changes G itself. The compiler rebinds the
        # variable named in the call to this (see ``set_target``).
        return _InPlace(sys) if nargout < 1 else sys

    def f_pole(self, sys):
        """``pole(sys)``: a column, real when no pole has an imaginary part."""
        p = api.pole(sys).reshape(-1, 1)
        return np.real_if_close(p)

    @_nargout
    def f_zero(self, sys, nargout=1):
        """``[z, gain] = zero(sys)``: the zeros as a column, as ``pole``'s."""
        if not _is_lti(sys):
            raise MatlabError("The input must be a dynamic system model (tf, "
                              "ss or zpk).", INVALID_VALUE)
        z = np.asarray(api.zero(sys)).reshape(-1, 1)
        if nargout < 2:
            return z
        if self._is_mimo(sys):
            raise MatlabError("zero: the gain is only for a model with one "
                              "input and one output.")
        return z, _zpk_gain(sys)

    def f_freqresp(self, sys, w):
        """The response at each frequency, ``ny × nu × numel(w)``: a SISO
        model gives ``1 × 1 × n`` (``squeeze`` it for a vector)."""
        w = np.atleast_1d(np.asarray(w, float)).reshape(-1)
        if ctl.isdtime(sys, strict=True):
            # A discrete model's frequency ω sits on the unit circle.
            ts = 1.0 if sys.dt is True else float(sys.dt)
            points = [np.exp(1j * x * ts) for x in w]
        else:
            points = [1j * x for x in w]
        ny, nu = sys.noutputs, sys.ninputs
        out = np.empty((ny, nu, len(w)), dtype=complex)
        for k, s in enumerate(points):
            out[:, :, k] = np.asarray(sys(s), dtype=complex).reshape(ny, nu)
        if len(w) == 1:
            return _nd(out[:, :, 0].reshape(ny, nu))
        return _nd(out)

    def f_isstable(self, sys):
        from ..core.stability import inside_stable_region
        return bool(np.all(inside_stable_region(sys, api.pole(sys))))

    @_nargout
    def f_pade(self, T, n=1, nargout=1):
        if not (_is_number(T) or (isinstance(T, np.ndarray) and T.size == 1)) \
                or isinstance(T, (str, complex)) or np.iscomplexobj(T) \
                or not float(np.real(_scalar_of(T))) >= 0 \
                or not math.isfinite(float(np.real(_scalar_of(T)))):
            raise MatlabError("pade: The time delay T must be a finite, "
                              "nonnegative real number.")
        if not _is_number(n) or isinstance(n, complex) or not (
                float(n) >= 1 and float(n) == int(n)):
            raise MatlabError("pade: The order N must be a positive "
                              "whole number.")
        G = api.pade(float(np.real(_scalar_of(T))), int(n))
        if nargout >= 2:
            G = ctl.tf(G)
            return (np.asarray(G.num[0][0], float),
                    np.asarray(G.den[0][0], float))
        return G

    def f_stepinfo(self, sys, *args):
        given = args
        args, options = _stepinfo_options(args)
        if isinstance(sys, np.ndarray) or (
                _is_number(sys) and not _is_lti(sys)):
            return _stepinfo_of_data(sys, args, options)
        if args:
            raise MatlabError("stepinfo: after a model come only the options "
                              "'SettlingTimeThreshold' and "
                              "'RiseTimeLimits'.")
        if self._is_mimo(sys):              # one struct for each channel
            from ..core.statespace import minimal
            channels = [sys[i, j] for j in range(sys.ninputs)
                        for i in range(sys.noutputs)]
            return StructArray(
                [self.f_stepinfo(minimal(g) if isinstance(g, ctl.StateSpace)
                                 else g, *given) for g in channels],
                rows=sys.noutputs)
        if not api._settles(sys):
            return Struct(api.stepinfo(sys))       # NaN, Peak = Inf
        else:
            # The plotting window is sized to frame the slowest pole; a zero
            # near the origin can make the response settle well after that.
            # MATLAB simulates until it has settled, so widen until it does.
            from ..core.timeresp import step_response, time_grid
            span = None
            options = {**options, "between": not getattr(sys, "dt", 0)} \
                if options else options
            for _ in range(6):
                info = Struct(api.stepinfo(sys, t=span))
                response = step_response(sys, t=span)
                t = np.asarray(response.t, float)
                y = np.asarray(response.y, float).reshape(-1)
                if options:
                    _measure_step(info, t.reshape(-1), y,
                                  info["SteadyState"], 0.0, options)
                settle = info.get("SettlingTime", np.nan)
                if not np.isfinite(info.get("SteadyState", np.nan)) or (
                        np.isfinite(settle) and settle < 0.9 * t[-1]):
                    break
                ts = getattr(sys, "dt", 0)
                if ts and ts > 0:        # a discrete model: whole samples
                    span = ts * np.arange(int(round(2.0 * t[-1] / ts)) + 1)
                else:
                    span = time_grid([sys], 2.0 * t[-1], 4000)
        info = _matlab_stepinfo(info, t.reshape(-1), y)
        if options:
            _measure_step(info, t.reshape(-1), y, info["SteadyState"], 0.0,
                          options)
        return info

    def f_estim(self, sys, given, *more):
        """
        ``estim(sys, p)``: the observer gain for the poles ``p``, a row.
        A matrix the size of a gain is MATLAB's ``estim(sys, L)``: the
        estimator itself. A column is that gain, whatever its numbers.
        """
        g = np.asarray(given)
        if not more and _is_lti(sys) and isinstance(sys, ctl.StateSpace) \
                and sys.nstates > 1 and _as2d(g).shape == (sys.nstates,
                                                          sys.noutputs):
            L = np.asarray(_as2d(g))
            n, ny = sys.nstates, sys.noutputs
            C = np.asarray(sys.C, float)
            return ctl.ss(np.asarray(sys.A, float) - L @ C, L,
                          np.vstack([C, np.eye(n)]),
                          np.zeros((ny + n, ny)), sys.dt)
        return api.estim(sys, given, *more)

    @_nargout
    def f_damp(self, sys, nargout=1):
        table = api.damp(sys)
        if nargout == 0:
            print(repr(table))
            return None
        wn, zeta, p = table
        out = (wn.reshape(-1, 1), zeta.reshape(-1, 1), p.reshape(-1, 1))
        return out[:nargout] if nargout >= 2 else out[0]

    # ── plot options ────────────────────────────────────────────

    def f_c2dOptions(self, *pairs):
        """``c2dOptions('Method', 'tustin', 'PrewarpFrequency', w)``: the
        options ``c2d`` takes in place of its method."""
        if len(pairs) % 2:
            raise MatlabError("c2dOptions: options come in name-value "
                              "pairs.")
        out = Struct(Method="zoh", FractDelayApproximationOrder=0.0,
                     PrewarpFrequency=0.0, TolIntegral=1e-6)
        for name, value in zip(pairs[::2], pairs[1::2], strict=False):
            key = next((k for k in out if k.lower() == _as_text(name).lower()),
                       None)
            if key is None:
                raise MatlabError(f"c2dOptions: unknown option "
                                  f"'{_as_text(name)}'.")
            out[key] = value
        return out

    def f_bodeoptions(self, *_):
        return PlotOptions("bode", _BODE_DEFAULTS)

    def f_nyquistoptions(self, *_):
        return PlotOptions("nyquist", {"Grid": "off", "ShowFullContour":
                                       "on"})

    def f_timeoptions(self, *_):
        return PlotOptions("time", _TIME_DEFAULTS)

    def f_stepDataOptions(self, *pairs):
        options = PlotOptions("stepData", {"InputOffset": 0.0,
                                           "StepAmplitude": 1.0})
        if len(pairs) % 2:
            raise MatlabError("stepDataOptions: give name, value pairs.")
        for name, value in zip(pairs[::2], pairs[1::2], strict=True):
            setattr(options, _as_text(name), value)
        return options

    def f_pzoptions(self, *_):
        return PlotOptions("pz", {"Grid": "off"})

    # ── response plots ──────────────────────────────────────────

    def _systems(self, args, names):
        """Split a plot command's inputs: systems, grid, options, names."""
        systems, labels, rest, options = [], [], [], None
        names = names or (None,) * len(args)
        for value, name in zip(args, names, strict=False):
            if _is_lti(value):
                systems.append(value)
                labels.append(name)
            elif isinstance(value, PlotOptions):
                options = value
            elif isinstance(value, str):
                continue
            else:
                rest.append(value)
        return systems, labels, rest, options

    def _label(self, spec: FigureSpec, labels) -> None:
        named = [t for t in spec.traces if t.label]
        for trace, label in zip(named, labels, strict=False):
            if label:
                trace.label = label
        for k, entry in enumerate(spec.extra.get("phase", [])):
            if k < len(labels) and labels[k]:
                spec.extra["phase"][k] = (entry[0], entry[1], labels[k])

    def _channel_panels(self, name, title, systems, labels, draw) -> None:
        """
        One panel for each output (row) and input (column) of the models.
        ``draw(channels, i, j)`` plots output i from input j of each model
        on the current axes.
        """
        ny, nu = systems[0].noutputs, systems[0].ninputs
        if any((g.noutputs, g.ninputs) != (ny, nu) for g in systems):
            raise MatlabError(f"{name}: models drawn together must have the "
                              f"same number of inputs and of outputs.")
        figs = self.rt.figures
        ours = figs.grid is not None and figs.grid.extra.get("channels") == (ny, nu)
        if figs.grid is not None and not ours and "channels" not in figs.grid.extra:
            raise MatlabError(f"{name}: a model with several inputs or outputs "
                              f"needs a figure of its own, not a subplot. "
                              f"Type figure first.")
        held = figs.hold and ours
        if not held:
            figs.clear_current()
        inputs, outputs = (
            [str(n) if not re.fullmatch(r"[uy]\[\d+\]", str(n))
             else f"{letter}{k + 1}" for k, n in enumerate(found)]
            for letter, found in (("u", systems[0].input_labels),
                                  ("y", systems[0].output_labels)))
        for i in range(ny):
            for j in range(nu):
                figs.subplot(ny, nu, (i * nu + j + 1,))
                figs.hold = held
                draw([g[i, j] for g in systems], i, j)
                spec = figs.current
                self._label(spec, labels)
                spec.title = f"{inputs[j]} → {outputs[i]}"
                if i < ny - 1:
                    spec.xlabel = ""
                if j:
                    spec.ylabel = ""
        figs.grid.title = title
        figs.grid.extra["channels"] = (ny, nu)

    def _time_plot(self, fn, args, nargout, names, title):
        systems, labels, rest, options = self._systems(args, names)
        if not systems:
            raise MatlabError(f"{title.split()[0].lower()} needs a system.")
        data = {}
        if isinstance(options, PlotOptions) and options._kind == "stepData":
            if fn is api.step:
                data = {"amplitude": options.get("StepAmplitude"),
                        "offset": options.get("InputOffset")}
            options = None
        t = rest[0] if rest else None
        if nargout == 0 and any(self._is_mimo(g) for g in systems):
            if t is None:
                from ..core.timeresp import time_grid
                channels = [g[i, j] for g in systems
                            for i in range(g.noutputs) for j in range(g.ninputs)]
                end = max(float(fn(g, plot=False)[0][-1]) for g in channels)
                data["grid"] = time_grid(channels, end)

            def draw(channels, i, j):
                level = data.get("offset", 0.0)
                if level and systems[0].ninputs > 1:
                    raise MatlabError("step: InputOffset is only drawn for a "
                                      "model with one input.")
                fn(*channels, t=t, **data)
                if options is not None:
                    _apply_options(self.rt.figures.current, options)
            self._channel_panels(title.split()[0].lower(), title, systems,
                                 labels, draw)
            return None
        if nargout == 0:
            if t is None and len(systems) > 1:
                from ..core.timeresp import time_grid
                # One time axis for every curve, long enough for the slowest.
                end = max(float(fn(g, plot=False)[0][-1]) for g in systems)
                data["grid"] = time_grid(systems, end)
            fn(*systems, t=t, **data)
            spec = self.rt.figures.current
            if spec is not None:
                self._label(spec, labels)
                if options is not None:
                    _apply_options(spec, options)
            return None
        if len(systems) > 1:
            raise MatlabError("Ask for outputs one system at a time.")
        if self._is_mimo(systems[0]) and nargout < 3 and isinstance(
                systems[0], ctl.TransferFunction):
            return self._channel_data(fn, systems[0], t, nargout, **data)
        if self._is_mimo(systems[0]) or nargout >= 3:
            return self._time_data(fn, systems[0], t, nargout, **data)
        t_out, y = fn(systems[0], t=t, plot=False, **data)
        y = np.asarray(y).reshape(-1, 1)
        t_col = np.asarray(t_out).reshape(-1, 1)
        return (y, t_col)[:nargout] if nargout >= 2 else y

    @staticmethod
    def _channel_data(fn, sys, t, nargout, offset=0.0, **data):
        """``[y, t] = step(sys)`` of a matrix of transfer functions, whose
        channels are simulated one by one at the same times."""
        if offset and sys.ninputs > 1:
            raise MatlabError("step: InputOffset needs a state-space model "
                              "here: use ss(sys).")
        channels = [[sys[i, j] for j in range(sys.ninputs)]
                    for i in range(sys.noutputs)]
        if t is None:
            # As far as the slowest goes, as finely as the fastest needs.
            own = [np.asarray(fn(g, plot=False)[0], float)
                   for row in channels for g in row]
            end = max(o[-1] for o in own)
            if ctl.isdtime(sys, strict=True):
                t = float(end)
            else:
                step = min(o[1] - o[0] for o in own)
                t = np.linspace(0.0, end, min(int(round(end / step)) + 1, 20_000))
        runs = [[fn(g, t=t, plot=False, offset=offset, **data) if offset
                 else fn(g, t=t, plot=False, **data) for g in row]
                for row in channels]
        t_col = np.asarray(runs[0][0][0], float).reshape(-1, 1)
        y = _nd(np.transpose([[np.asarray(r[1], float).reshape(-1)
                               for r in row] for row in runs], (2, 0, 1)))
        return (y, t_col)[:nargout] if nargout >= 2 else y

    def _time_data(self, fn, sys, t, nargout, amplitude=1.0, offset=0.0):
        """``[y, t, x] = step(sys, ...)`` for a MIMO model (``y`` is
        ``N × ny × nu``, ``y(:, i, j)`` the answer of output i to input j)
        and for the state output ``x`` of a state-space model."""
        from ..core.timeresp import (
            _auto_tspan,
            even_response,
            impulse_response,
            step_response,
        )
        if t is None and sys.ninputs * sys.noutputs == 1:
            t = even_response(step_response if fn is api.step
                              else impulse_response, sys).t
            if np.ptp(np.diff(t)) > 1e-6 * t[-1] / len(t):
                t = np.linspace(0.0, t[-1], len(t))   # python-control's need
        elif t is None:
            t = _auto_tspan(sys)
        elif _is_number(t) or np.ndim(t) == 0:
            t = np.linspace(0.0, float(t), 101) if not ctl.isdtime(
                sys, strict=True) else np.arange(
                    0.0, float(t) + 1e-12, _auto_tspan(sys)[1])
        run = (ctl.step_response if fn is api.step
               else ctl.impulse_response)
        t = np.asarray(t, float).reshape(-1)
        outputs, states = _whole_run(run, sys, t)
        y = np.transpose(outputs, (2, 0, 1))
        y = y * amplitude
        rest_state = None
        if offset:
            # Before t = 0 every input sits at the offset, and the model is
            # at rest there.
            dc, rest_state = api.offset_response(sys, offset)
            y = y + dc.reshape(1, -1, 1)
        t_col = t.reshape(-1, 1)
        if y.shape[1] * y.shape[2] == 1:
            y = y.reshape(-1, 1)
        else:
            y = _nd(y)
        if nargout >= 3:
            if not isinstance(sys, ctl.StateSpace):
                raise MatlabError("The state output of step and impulse "
                                  "needs a state-space model: use ss(sys).")
            x = states * amplitude
            if rest_state is not None:
                x = x + rest_state.reshape(-1, 1, 1)
            x = x[:, 0, :].T if x.shape[1] == 1 else _nd(
                np.transpose(x, (2, 0, 1)))
            return (y, t_col, x)
        return (y, t_col)[:nargout] if nargout >= 2 else y

    @_named
    @_nargout
    def f_step(self, *args, nargout=1, names=None):
        return self._time_plot(api.step, args, nargout, names,
                               "Step Response")

    f_stepplot = f_step

    @_named
    @_nargout
    def f_impulse(self, *args, nargout=1, names=None):
        return self._time_plot(api.impulse, args, nargout, names,
                               "Impulse Response")

    f_impulseplot = f_impulse

    @_nargout
    def f_lsim(self, sys, u=None, t=None, x0=None, method=None, *extra,
               nargout=1):
        _need_lti(self, "lsim", sys)
        if extra:
            raise too_many_inputs()
        if u is None:
            raise MatlabError("Not enough input arguments.", "MATLAB:minrhs")
        if isinstance(x0, str) and method is None:
            x0, method = None, x0              # lsim(sys, u, t, 'zoh')
        if isinstance(t, str):
            raise MatlabError("lsim: The time vector T must be numeric.")
        method = "auto" if method is None else str(method).lower()
        if method not in ("auto", "zoh", "foh", "linear", "block",
                          "tustin"):
            raise MatlabError(f"lsim: unknown interpolation method "
                              f"'{method}'; use 'zoh' or 'foh'.")
        method = {"block": "zoh", "linear": "foh"}.get(method, method)
        if t is None:
            dt = getattr(sys, "dt", 0)
            if not dt:
                raise MatlabError("Not enough input arguments: lsim of a "
                                  "continuous model needs the time vector "
                                  "T.", "MATLAB:minrhs")
            dt = 1.0 if dt is True else float(dt)
            n = np.size(u) if np.ndim(u) < 2 or sys.ninputs == 1                 else np.shape(u)[0]
            t = np.arange(n) * dt
        sys = api._realised(sys)
        try:
            out = api.lsim(sys, u, t, x0=x0, plot=(nargout == 0),
                           method=method)
        except ValueError as exc:
            raise MatlabError(f"lsim: {exc}") from None
        if nargout == 0:
            return None
        t_out, y = out
        y = np.asarray(y)
        y = y.reshape(-1, 1) if y.ndim < 2 else y
        if nargout >= 3:
            states = _state_model("lsim", sys)
            x = y[:, :0]
            if states.nstates:
                x = np.asarray(api.lsim(
                    states, u, t, x0=x0, plot=False, method=method)[1])
                x = x.reshape(len(y), states.nstates)
            return y, np.asarray(t_out).reshape(-1, 1), x
        return (y, np.asarray(t_out).reshape(-1, 1))[:nargout] \
            if nargout >= 2 else y

    @_nargout
    def f_initial(self, sys, x0, t=None, nargout=1):
        _need_lti(self, "initial", sys)
        states = _state_model("initial", sys) if nargout >= 3 else None
        x0 = np.asarray(x0).reshape(-1)
        n = getattr(sys, "nstates", None)
        if n is not None and x0.size not in (1, n):
            # Checked here, not left to python-control, whose wording for
            # it changes between versions.
            raise MatlabError("The initial state must have one entry per "
                              "state of the model.", INVALID_VALUE)
        out = api.initial(sys, x0, t=t,
                          plot=(nargout == 0))
        if nargout == 0:
            return None
        t_out, y = out
        t_out = np.asarray(t_out).reshape(-1, 1)
        y = np.asarray(y)                   # outputs by samples
        y = y.reshape(-1, 1) if y.ndim < 2 else y.T
        if states is not None:
            x = y[:, :0]
            if states.nstates:
                x = np.asarray(api.initial(states, x0, t=t, plot=False)[1])
                x = x.reshape(-1, 1) if x.ndim < 2 else x.T
            return y, t_out, x
        return (y, t_out)[:nargout] if nargout >= 2 else y

    @staticmethod
    def _freq_grid(rest):
        if not rest:
            return None
        w = rest[0]
        if isinstance(w, (Cell, list, tuple)) and len(w) == 2:
            lo, hi = float(np.real(w[0])), float(np.real(w[1]))
            return np.logspace(np.log10(lo), np.log10(hi), 500)
        if _is_number(w) or isinstance(w, np.ndarray):
            return np.atleast_1d(np.asarray(w, float)).reshape(-1)
        return w

    @staticmethod
    def _siso_nd(x):
        """A SISO response as MATLAB's ``ny × nu × N`` (``1×1×N``)."""
        return _nd(np.asarray(x).reshape(1, 1, -1))

    @staticmethod
    def _is_mimo(sys) -> bool:
        return getattr(sys, "ninputs", 1) * getattr(sys, "noutputs", 1) != 1

    def _frequency_panels(self, plot, title, systems, labels, w,
                          options) -> None:
        """One Bode, Nyquist or Nichols plot for each input and output."""
        if w is None:
            # The same frequencies in every panel: all that any of them needs.
            grids = [np.asarray(api.bode(g[i, j], plot=False)[2])
                     for g in systems for i in range(g.noutputs)
                     for j in range(g.ninputs) if self._answers(g, i, j)]
            if grids:
                w = np.logspace(math.log10(min(float(g[0]) for g in grids)),
                                math.log10(max(float(g[-1]) for g in grids)), 800)

        def draw(channels, i, j):
            extra = ([] if w is None else [w]) + ([options] if options else [])
            plot(*channels, *extra, nargout=0)
            spec = self.rt.figures.current
            # One channel says nothing about the stability of the whole loop.
            spec.extra.pop("counts", None)
            if not any(self._answers(g, i, j) for g in systems):
                spec.traces.clear()        # nothing gets through: an empty panel
                spec.extra.pop("phase", None)
        self._channel_panels(plot.__name__.removeprefix("f_"), title, systems,
                             labels, draw)

    @staticmethod
    def _answers(sys, i, j) -> bool:
        """Whether output i hears input j at all."""
        if isinstance(sys, ctl.TransferFunction):
            return bool(np.any(sys.num[i][j]))
        A, b, c = (np.asarray(m, float) for m in (sys.A, sys.B[:, j], sys.C[i, :]))
        if sys.D[i, j]:
            return True
        for _ in range(sys.nstates):
            if abs(c @ b) > 1e-12 * np.linalg.norm(c) * np.linalg.norm(b):
                return True
            b = A @ b
        return False

    @staticmethod
    def _mimo_freq(sys, w, fetch):
        """
        The responses of every input/output pair of a MIMO model as
        ``ny × nu × N`` arrays, on one frequency grid. ``fetch(siso, w)``
        gives ``(a, b, omega)`` for one pair; with no ``w`` the widest of
        the pairs' own grids is used for all.
        """
        ny, nu = sys.noutputs, sys.ninputs
        subs = [[sys[i, j] for j in range(nu)] for i in range(ny)]
        if w is None:
            grids = [np.asarray(fetch(g, None)[2], float)
                     for row in subs for g in row]
            grids = [g[g > 0] for g in grids]
            w = np.unique(max(grids, key=lambda g: g.max() / g.min()))
        w = np.atleast_1d(np.asarray(w, float)).reshape(-1)
        a = np.empty((ny, nu, len(w)))
        b = np.empty((ny, nu, len(w)))
        for i in range(ny):
            for j in range(nu):
                x, y, _ = fetch(subs[i][j], w)
                a[i, j, :] = np.asarray(x).reshape(-1)
                b[i, j, :] = np.asarray(y).reshape(-1)
        return _nd(a), _nd(b), w

    @_named
    @_nargout
    def f_bode(self, *args, nargout=1, names=None):
        systems, labels, rest, options = self._systems(args, names)
        if not systems:
            raise MatlabError("bode needs a system.")
        w = self._freq_grid(rest)
        if nargout == 0:
            if any(self._is_mimo(g) for g in systems):
                self._frequency_panels(self.f_bode, "Bode Diagram", systems,
                                       labels, w, options)
                return None
            if w is None and len(systems) > 1:
                # One frequency axis spanning every system's own range.
                grids = [np.asarray(api.bode(g, plot=False)[2])
                         for g in systems]
                lo = min(float(g[0]) for g in grids)
                hi = max(float(g[-1]) for g in grids)
                w = np.logspace(np.log10(lo), np.log10(hi), 800)
            api.bode(*systems, w=w)
            spec = self.rt.figures.current
            if spec is not None:
                # MATLAB's bode draws no margin markers; margin(G) does.
                spec.extra.pop("margins", None)
                if options is not None:
                    _apply_options(spec, options, systems)
                self._label(spec, labels)
            return None
        if self._is_mimo(systems[0]):
            def one(g, grid):
                m, p, om = api.bode(g, w=grid, plot=False)
                return np.asarray(m), np.asarray(p), om
            mag, phase, omega = self._mimo_freq(systems[0], w, one)
            out = (mag, phase, omega)
            return out[:nargout] if nargout >= 2 else out[0]
        mag, phase, omega = api.bode(systems[0], w=w, plot=False)
        if options is not None and str(options.get(
                "PhaseMatching", "off")).lower() == "on":
            phase = _match_phase(systems[0], omega, phase, options)
        out = (self._siso_nd(mag), self._siso_nd(phase), np.asarray(omega))
        return out[:nargout] if nargout >= 2 else out[0]

    f_bodeplot = f_bode

    @_named
    @_nargout
    def f_margin(self, *args, nargout=1, names=None):
        systems, labels, _rest, _ = self._systems(args, names)
        if not systems:
            raise MatlabError("margin needs a system.")
        gm, pm, wcg, wcp = api.margin(systems[0])
        if nargout >= 1:
            return (gm, pm, wcg, wcp)[:nargout] if nargout >= 2 else gm
        api.bode(systems[0])
        spec = self.rt.figures.current
        gm_db = 20 * math.log10(gm) if gm and np.isfinite(gm) else math.inf
        title = (f"Gm = {_number(gm_db)} dB (at {_number(wcg)} rad/s), "
                 f"Pm = {_number(pm)} deg (at {_number(wcp)} rad/s)")
        if spec is not None:
            spec.title = title
            self._label(spec, labels)
        print(title)
        return None

    @_named
    @_nargout
    def f_nyquist(self, *args, nargout=1, names=None):
        systems, labels, rest, options = self._systems(args, names)
        _need_system("nyquist", args, systems)
        w = self._freq_grid(rest)
        if nargout == 0:
            if any(self._is_mimo(g) for g in systems):
                self._frequency_panels(self.f_nyquist, "Nyquist Diagram",
                                       systems, labels, w, options)
                return None
            api.nyquist(*systems, w=w)
            spec = self.rt.figures.current
            if spec is not None:
                self._label(spec, labels)
                if options is not None and str(
                        options.get("Grid", "off")).lower() == "on":
                    spec.extra["grid"] = "on"         # the M-circles
            return None
        if self._is_mimo(systems[0]):
            def one(g, grid):
                d = api.nyquist(g, w=grid, plot=False)
                return d.H_pos.real, d.H_pos.imag, d.omega
            out = self._mimo_freq(systems[0], w, one)
            return out[:nargout] if nargout >= 2 else out[0]
        data = api.nyquist(systems[0], w=w, plot=False)
        out = (self._siso_nd(data.H_pos.real), self._siso_nd(data.H_pos.imag),
               np.asarray(data.omega))
        return out[:nargout] if nargout >= 2 else out[0]

    f_nyquistplot = f_nyquist
    f_lsimplot = f_lsim
    f_initialplot = f_initial

    @_named
    @_nargout
    def f_nichols(self, *args, nargout=1, names=None):
        systems, labels, rest, _ = self._systems(args, names)
        _need_system("nichols", args, systems)
        if nargout == 0:
            if any(self._is_mimo(g) for g in systems):
                self._frequency_panels(self.f_nichols, "Nichols Chart", systems,
                                       labels, self._freq_grid(rest), None)
                return None
        elif self._is_mimo(systems[0]):
            def one(g, grid):
                d = api.nichols(g, w=grid, plot=False)
                return 10 ** (np.asarray(d.mag_dB) / 20), d.phase_deg, d.omega
            out = self._mimo_freq(systems[0], self._freq_grid(rest), one)
            return out[:nargout] if nargout >= 2 else out[0]
        data = api.nichols(*systems, w=self._freq_grid(rest),
                           plot=(nargout == 0))
        if nargout == 0:
            return None
        if isinstance(data, list):
            data = data[0]
        # ``[mag, phase, w]``: magnitude in absolute units, phase in degrees.
        out = (self._siso_nd(10 ** (np.asarray(data.mag_dB) / 20)),
               self._siso_nd(data.phase_deg), np.asarray(data.omega))
        return out[:nargout] if nargout >= 2 else out[0]

    f_nicholsplot = f_nichols

    def f_ngrid(self, *args):
        """
        ``ngrid``: the Nichols chart's M- and N-contours on the current axes.
        ``ngrid('new')`` starts empty axes, and holds them for the plot to come.
        """
        figs = self.rt.figures
        if args and str(args[0]).lower() == "new":
            figs.collect(FigureSpec("xy", "Nichols Chart", "Phase (°)",
                                    "|L| (dB)"))
            figs.hold = True
        spec = figs.ensure()
        spec.extra["nichols"] = True
        spec.extra["grid"] = "on"

    def f_sgrid(self, *args):
        """
        ``sgrid``: lines of constant damping and natural frequency on the
        current axes. ``sgrid(z, wn)`` draws the ones given; ``sgrid('new')``
        starts empty axes, and holds them for the plot to come.
        """
        self._damping_grid("s", args)

    def f_zgrid(self, *args):
        """``zgrid``: :meth:`f_sgrid` for a sampled system, on the z-plane;
        ``zgrid(z, wn)`` takes ``wn`` in radians per sample."""
        self._damping_grid("z", args)

    def _damping_grid(self, plane: str, args) -> None:
        figs = self.rt.figures
        args = list(args)
        if args and isinstance(args[-1], str) and args[-1].lower() == "new":
            args.pop()
            figs.collect(FigureSpec("xy", "", "Re", "Im"))
            figs.hold = True
        if len(args) not in (0, 2, 3):
            raise MatlabError(f"{plane}grid takes the damping ratios and the "
                              f"natural frequencies: {plane}grid(z, wn).")
        spec = figs.ensure()
        spec.extra.update(grid="on", plane=plane)
        if args:
            zetas, omegas = (np.asarray(a, float).reshape(-1)
                             for a in args[:2])
            if plane == "z" and len(args) == 3:         # wn in rad/s, and T
                omegas = omegas * float(_scalar_of(args[2]))
            spec.extra["damping_grid"] = (zetas, omegas)

    @_named
    @_nargout
    def f_pzmap(self, *args, nargout=1, names=None):
        systems, labels, _rest, _ = self._systems(args, names)
        _need_system("pzmap", args, systems)
        if nargout == 0:
            api.pzmap(*systems)
            return None
        out = (api.pole(systems[0]).reshape(-1, 1),
               api.zero(systems[0]).reshape(-1, 1))
        return out[:nargout] if nargout >= 2 else out[0]

    f_pzplot = f_pzmap

    @_named
    @_nargout
    def f_rlocus(self, *args, nargout=1, names=None):
        systems, labels, rest, _ = self._systems(args, names)
        _need_system("rlocus", args, systems)
        if len(rest) > 1:
            raise too_many_inputs()
        k = rest[0] if rest else None
        if nargout == 0:
            api.rlocus(systems[0], k)
            return None
        roots, gains = api.rlocus(systems[0], k, plot=False)
        out = (np.asarray(roots).T, np.asarray(gains))
        return out[:nargout] if nargout >= 2 else out[0]

    f_rlocusplot = f_rlocus

_pages.install(_Library)
_chars.install(_Library)


# ──────────────────────────────────────────────────────────────
#  Helpers for the library
# ──────────────────────────────────────────────────────────────

def _pause_for(seconds: float) -> None:
    """What ``pause(t)`` waits with — a seam the tests replace."""
    time.sleep(seconds)


lib_handles.wrap_plots(_Library)
add_distributions(_Library)


def _bin_edges(data: np.ndarray, bins=None) -> np.ndarray:
    """
    ``histcounts``' bin edges: the edges given; ``n`` bins of a round width;
    or, by default, one bin per whole number for whole numbers no more than
    50 apart, and Scott's rule rounded to a 1-2-3-5 width for the rest. The
    edges lie on multiples of the width, as MATLAB's do.
    """
    if bins is not None and _numel(bins) > 1:
        return np.asarray(bins, float).reshape(-1)
    lo, hi = (float(np.min(data)), float(np.max(data))) if data.size \
        else (0.0, 0.0)
    n = None if bins is None else int(_scalar_of(bins))
    if n is None and data.size and hi - lo <= 50 \
            and np.array_equal(np.round(data), data):
        return np.arange(lo - 0.5, hi + 1.0)
    scale = max(abs(lo), abs(hi))
    if hi - lo <= max(math.sqrt(math.ulp(scale)), 2.3e-308):    # one value
        n = n or 1
        room = max(1, math.ceil(n * math.ulp(scale)))
        left = math.floor(2 * (lo - room / 4)) / 2
        right = math.ceil(2 * (hi + room / 4)) / 2
        return np.linspace(left, right, n + 1)
    raw = (hi - lo) / n if n else \
        3.5 * float(np.std(data, ddof=1)) / data.size ** (1 / 3)
    raw = max(raw, math.ulp(scale))
    width = _round_width(raw, bool(n))
    left = min(width * math.floor(lo / width), lo)
    if n is None:
        n = max(1, math.ceil((hi - left) / width))
    elif n > 1:
        least, most = (hi - left) / n, (hi - left) / (n - 1)
        step = 10.0 ** math.floor(math.log10(most - least))
        width = step * math.ceil(least / step)
    edges = left + width * np.arange(n + 1.0)
    edges[-1] = max(edges[-1], hi)
    return edges


def _round_width(raw: float, down: bool = False) -> float:
    """1, 2, 3, 5 or 10 times a power of ten near ``raw``; its first digit
    alone with ``down``."""
    power = 10.0 ** math.floor(math.log10(raw))
    rel = raw / power
    if down:
        return power * math.floor(rel)
    return power * (1 if rel < 1.5 else 2 if rel < 2.5 else 3 if rel < 4
                    else 5 if rel < 7.5 else 10)


# ── audio files ──────────────────────────────────────────────────

_SUBTYPE_BITS = {"PCM_U8": 8, "PCM_S8": 8, "PCM_16": 16, "PCM_24": 24,
                 "PCM_32": 32, "FLOAT": 32, "DOUBLE": 64}


def _soundfile():
    try:
        import soundfile
    except Exception:                                    # noqa: BLE001
        return None
    return soundfile


def _wav_header(path: str) -> dict:
    """The ``fmt `` and ``data`` chunks of a RIFF WAVE file."""
    info: dict = {}
    with open(path, "rb") as fh:
        riff = fh.read(12)
        if len(riff) < 12 or riff[:4] != b"RIFF" or riff[8:] != b"WAVE":
            raise MatlabError(f"{os.path.basename(path)} is not a WAVE "
                              f"file this reader understands.")
        while True:
            head = fh.read(8)
            if len(head) < 8:
                break
            chunk, size = head[:4], struct.unpack("<I", head[4:])[0]
            if chunk == b"fmt ":
                body = fh.read(size)
                tag, channels, rate, _, align, bits = struct.unpack(
                    "<HHIIHH", body[:16])
                if tag == 0xFFFE and len(body) >= 26:     # extensible
                    tag = struct.unpack("<H", body[24:26])[0]
                info.update(tag=tag, channels=channels, rate=rate,
                            align=align, bits=bits)
                fh.seek(size & 1, 1)
            elif chunk == b"data":
                info.update(offset=fh.tell(), size=size)
                fh.seek(size + (size & 1), 1)
            else:
                fh.seek(size + (size & 1), 1)
    if "tag" not in info or "offset" not in info:
        raise MatlabError(f"{os.path.basename(path)} has no audio data.")
    info["frames"] = info["size"] // max(info["align"], 1)
    return info


def _audio_info(path: str) -> dict:
    sf = _soundfile()
    if sf is not None:
        try:
            i = sf.info(path)
            return {"channels": i.channels, "rate": int(i.samplerate),
                    "frames": int(i.frames),
                    "bits": _SUBTYPE_BITS.get(i.subtype, 16)}
        except Exception:                                # noqa: BLE001
            pass
    h = _wav_header(path)
    return {k: h[k] for k in ("channels", "rate", "frames", "bits")}


def _read_audio(path: str, native: bool = False):
    """Samples as a frames × channels array (doubles in [-1, 1])."""
    sf = _soundfile()
    if sf is not None and not native:
        try:
            y, rate = sf.read(path, dtype="float64", always_2d=True)
            return y, int(rate), _audio_info(path)
        except Exception:                                # noqa: BLE001
            pass
    h = _wav_header(path)
    with open(path, "rb") as fh:
        fh.seek(h["offset"])
        raw = fh.read(h["frames"] * h["align"])
    bits, tag = h["bits"], h["tag"]
    if tag == 3:
        y = np.frombuffer(raw, "<f4" if bits == 32 else "<f8").astype(float)
        ints = None
    elif tag == 1 and bits in (8, 16, 24, 32):
        if bits == 24:
            b = np.frombuffer(raw, np.uint8).reshape(-1, 3).astype(np.int32)
            ints = b[:, 0] | (b[:, 1] << 8) | (b[:, 2] << 16)
            ints = np.where(ints >= 1 << 23, ints - (1 << 24), ints)
        else:
            ints = np.frombuffer(raw, {8: np.uint8, 16: "<i2",
                                       32: "<i4"}[bits])
        y = (ints.astype(float) - 128) / 128 if bits == 8 else \
            ints.astype(float) / 2.0 ** (bits - 1)
    else:
        raise MatlabError(f"{os.path.basename(path)}: {bits}-bit audio "
                          f"(format {tag}) is not supported.")
    shape = (-1, h["channels"])
    if native and ints is not None:
        y = ints                       # uint8, int16 or int32, as MATLAB's
    return y.reshape(shape), int(h["rate"]), {
        k: h[k] for k in ("channels", "rate", "frames", "bits")}


def _write_audio(path: str, data: np.ndarray, rate: int, bits: int) -> None:
    """
    Write frames × channels samples. Integer depths clip to [-1, 1) and
    scale by 2^(bits-1), as MATLAB does; 32 and 64 bits write floats.
    """
    if bits not in (8, 16, 24, 32, 64):
        raise MatlabError("BitsPerSample must be 8, 16, 24, 32 or 64.")
    data = np.asarray(data, float)
    if not path.lower().endswith(".wav"):
        sf = _soundfile()
        if sf is None:
            raise MatlabError("Only .wav files can be written here "
                              "(install the soundfile package for others).")
        subtype = {8: "PCM_U8", 16: "PCM_16", 24: "PCM_24", 32: "FLOAT",
                   64: "DOUBLE"}[bits]
        sf.write(path, data, rate, subtype=subtype)
        return
    channels = data.shape[1]
    if bits >= 32:
        payload = data.astype("<f4" if bits == 32 else "<f8").tobytes()
        tag = 3
    else:
        scale = 2.0 ** (bits - 1)
        ints = np.clip(np.round(data * scale), -scale, scale - 1)
        if bits == 8:
            payload = (ints + 128).astype(np.uint8).tobytes()
        elif bits == 16:
            payload = ints.astype("<i2").tobytes()
        else:
            payload = ints.astype("<i4").view(np.uint8).reshape(
                -1, 4)[:, :3].tobytes()
        tag = 1
    align = channels * bits // 8
    fmt = struct.pack("<HHIIHH", tag, channels, rate, rate * align, align,
                      bits)
    chunks = [b"fmt ", struct.pack("<I", len(fmt)), fmt]
    if tag == 3:                     # float files carry a sample count
        chunks += [b"fact", struct.pack("<II", 4, data.shape[0])]
    chunks += [b"data", struct.pack("<I", len(payload)), payload]
    if len(payload) & 1:
        chunks.append(b"\0")
    body = b"".join(chunks)
    with open(path, "wb") as fh:
        fh.write(b"RIFF" + struct.pack("<I", 4 + len(body)) + b"WAVE" + body)


_PLAYERS: list = []


def _play(data: np.ndarray, rate: float) -> bool:
    """
    Start playing frames × channels samples in [-1, 1] and return at once;
    False when there is nothing to play them on. sounddevice if it is
    installed, else Qt Multimedia (which ships with PySide6).
    """
    try:
        import sounddevice
        sounddevice.play(data, int(round(rate)))
        return True
    except Exception:                                    # noqa: BLE001
        pass
    try:
        from PySide6.QtCore import QBuffer, QByteArray, QCoreApplication, QIODevice
        from PySide6.QtMultimedia import QAudio, QAudioFormat, QAudioSink, QMediaDevices
        if QCoreApplication.instance() is None:
            return False
        device = QMediaDevices.defaultAudioOutput()
        fmt = QAudioFormat()
        fmt.setSampleRate(int(round(rate)))
        fmt.setChannelCount(int(data.shape[1]))
        fmt.setSampleFormat(QAudioFormat.SampleFormat.Int16)
        if device.isNull() or not device.isFormatSupported(fmt):
            return False
        buffer = QBuffer()
        buffer.setData(QByteArray((data * 32767).astype("<i2").tobytes()))
        buffer.open(QIODevice.OpenModeFlag.ReadOnly)
        sink = QAudioSink(device, fmt)
        sink.start(buffer)
        # Keep each player alive until it has finished.
        _PLAYERS[:] = [p for p in _PLAYERS
                       if p[0].state() == QAudio.State.ActiveState]
        _PLAYERS.append((sink, buffer))
        return True
    except Exception:                                    # noqa: BLE001
        pass
    return _play_winsound(data, rate) or _play_afplay(data, rate)


def stop_sound() -> None:
    """End whatever :func:`_play` started."""
    for sink, _buffer in _PLAYERS:
        sink.stop()
    _PLAYERS.clear()
    if "sounddevice" in sys.modules:
        sys.modules["sounddevice"].stop()
    if sys.platform == "win32":
        import winsound
        try:
            winsound.PlaySound(None, 0)
        except RuntimeError:
            pass


def _sound_file(data: np.ndarray, rate: float) -> str:
    """
    A .wav of ``data`` that lives until Evans exits: both last resorts play
    asynchronously, so the file has to outlive the call.
    """
    import atexit
    import tempfile

    handle, path = tempfile.mkstemp(prefix="evans-sound-", suffix=".wav")
    os.close(handle)
    if not _SOUND_FILES:
        atexit.register(_remove_sound_files)
    _SOUND_FILES.append(path)
    _write_audio(path, data, int(round(rate)), 16)
    return path


def _play_afplay(data: np.ndarray, rate: float) -> bool:
    """
    The last resort on a Mac: ``afplay``, which every macOS ships in
    /usr/bin. The packaged app has no Qt Multimedia there either.
    """
    if sys.platform != "darwin":
        return False
    import subprocess

    try:
        subprocess.Popen(["/usr/bin/afplay", _sound_file(data, rate)],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except (OSError, RuntimeError, ValueError):
        return False
    return True


def _play_winsound(data: np.ndarray, rate: float) -> bool:
    """
    The last resort on Windows: the standard library's winsound.

    The packaged app has neither sounddevice (not a dependency) nor Qt
    Multimedia (left out of the bundle for its size), so sound() was silent
    there. winsound plays a .wav file asynchronously and lets Windows
    resample any rate. The file must outlive the call, so each sound gets
    its own temporary file, removed when Evans exits.
    """
    if sys.platform != "win32":
        return False
    try:
        import winsound
    except ImportError:
        return False
    try:
        winsound.PlaySound(_sound_file(data, rate),
                           winsound.SND_FILENAME | winsound.SND_ASYNC
                           | winsound.SND_NODEFAULT)
    except (OSError, RuntimeError, ValueError):
        return False
    return True


_SOUND_FILES: list[str] = []


def _remove_sound_files() -> None:
    try:
        import winsound
        winsound.PlaySound(None, 0)               # stop, release the file
    except Exception:                               # noqa: BLE001
        pass
    for path in _SOUND_FILES:
        try:
            os.remove(path)
        except OSError:
            pass


# ── .mat files ───────────────────────────────────────────────────

def _to_mat(value):
    """A workspace value in the form ``scipy.io.savemat`` writes."""
    if isinstance(value, Struct):
        return {k: _to_mat(v) for k, v in value.items()}
    if isinstance(value, StructArray):
        # A record array is a struct array; an object array would be a cell.
        names = list(dict.fromkeys(k for e in value for k in e)) or list(value.fields)
        out = np.empty(value.nd if value.nd and value else value.empty_dims
                       if value.empty_dims and not value else value.dims,
                       dtype=[(n, object) for n in names] if names else object)
        flat = out.reshape(-1, order="F") if names else []
        for k, element in enumerate(value):
            if names:
                for n in names:
                    flat[k][n] = _to_mat(element.get(n))
        if names and value:
            out = flat.reshape(out.shape, order="F")
        return out
    if isinstance(value, Cell):
        shape = (value.nd if value.nd and math.prod(value.nd) == len(value)
                 else value.dims)
        out = np.empty(len(value), dtype=object)
        for k, v in enumerate(value):
            out[k] = _to_mat(v)
        return out.reshape(shape, order="F")
    if isinstance(value, CharMatrix):
        return np.array(value.rows)
    if value is None:
        return np.zeros((0, 0))
    # A Python int is a MATLAB double; savemat would write it as int64. A
    # subclass of a number (complex(a, 0)) it would write as a struct.
    if isinstance(value, int) and not isinstance(value, bool):
        return float(value)
    if isinstance(value, complex):
        return complex(value)
    if isinstance(value, np.ndarray):
        return value.view(np.ndarray)
    return value


def _skipped_variable(warning: str) -> str:
    """The variable a "cannot be loaded" warning is about: its first quote."""
    return re.split(r"[.({]", warning.split("'")[1])[0]


def _refuse_append(path: str, skipped: list[str], chosen) -> None:
    """Stop ``save -append`` from rewriting a file without what it can't read."""
    lost = [n for n in dict.fromkeys(map(_skipped_variable, skipped))
            if n not in chosen]
    if lost:
        names = ", ".join(f"'{n}'" for n in lost)
        raise MatlabError(
            f"Unable to append to '{os.path.basename(path)}': Evans cannot "
            f"read {names} in it, and saving would lose that data. Save to "
            f"another file.")


def _opaque_class(value) -> str | None:
    """The class of a value scipy could only read as raw bytes, else None."""
    from scipy.io.matlab import MatlabFunction, MatlabOpaque
    if isinstance(value, MatlabFunction):
        return "function_handle"
    if not isinstance(value, MatlabOpaque):
        return None
    # scipy 1.18 calls the fields _TypeSystem and _Class; 1.14 called them s0 to
    # s2, and lost the variable's name (see _opaque_variables).
    field = "_Class" if "_Class" in (value.dtype.names or ()) else "s2"
    name = value.reshape(-1)[0][field] if value.size else b""
    return (name.decode("ascii", "replace") if isinstance(name, bytes)
            else str(name)) or "object"


class _Decoded:
    """A value already in Evans's own types, inside an array of loadmat's."""

    def __init__(self, value) -> None:
        self.value = value


def _open_objects(value, where: str, skipped: list[str], objects):
    """
    ``value`` with every table or other object inside it read, or emptied and
    noted when Evans has no such class.
    """
    from .matobjects import Unsupported, is_reference
    cls = _opaque_class(value)
    if cls is not None or is_reference(value):
        try:
            if objects is None or cls == "function_handle":
                raise Unsupported(cls)
            ref = value if cls is None else value.reshape(-1)[0][-1]
            return _Decoded(objects.get(ref))
        except Unsupported as exc:
            skipped.append(f"'{where}' of class '{cls or exc}' cannot be "
                           f"loaded and was left empty.")
        return np.zeros((0, 0))
    if not isinstance(value, np.ndarray):
        return value
    many = value.size > 1
    for k, index in enumerate(np.ndindex(value.shape), 1):
        if value.dtype.names:
            for n in value.dtype.names:
                at = f"{where}({k}).{n}" if many else f"{where}.{n}"
                value[index][n] = _open_objects(value[index][n], at, skipped,
                                                objects)
        elif value.dtype == object:
            value[index] = _open_objects(value[index], f"{where}{{{k}}}",
                                         skipped, objects)
        else:
            break
    return value


def _mat5_elements(path: str):
    """
    Each top-level part of a version 5 file, and the hidden one the header
    points at, as ``(starts at, a file holding only that part)``.
    """
    import io
    import struct
    with open(path, "rb") as f:
        data = f.read()
    header, at = data[:128], 128
    order = "<" if header[126:128] == b"IM" else ">"
    while at + 8 <= len(data):
        size = struct.unpack(order + "I", data[at + 4:at + 8])[0]
        yield at, io.BytesIO(header + data[at:at + 8 + size])
        at += 8 + size


def _mat5_objects(path: str):
    """The :class:`.matobjects.Objects` of a version 5 file, or None."""
    import io
    import struct

    import scipy.io
    with open(path, "rb") as f:
        header = f.read(128)
    if header[126:128] != b"IM":
        return None
    hidden = struct.unpack("<Q", header[116:124])[0]
    stream = next((s for at, s in _mat5_elements(path) if at == hidden), None)
    if stream is None:
        return None
    raw = next(v for v in scipy.io.loadmat(stream).values()
               if isinstance(v, np.ndarray)).astype(np.uint8).tobytes("F")
    size = struct.unpack("<I", raw[12:16])[0]
    inner = b"".ljust(124) + raw[:4] + raw[8:16 + size]
    # As in _read_mat5: MATLAB's classes, with complex kept complex.
    typed, plain = (next(v for v in scipy.io.loadmat(
        io.BytesIO(inner), mat_dtype=t).values()
        if isinstance(v, np.ndarray)) for t in (True, False))
    if "MCOS" not in (typed.dtype.names or ()):
        return None
    return _hidden_cells(*(v.reshape(-1)[0]["MCOS"].reshape(-1)[0][-1]
                           .reshape(-1, order="F") for v in (typed, plain)))


def _hidden_cells(typed, plain):
    from .matobjects import Objects, Unsupported

    def heap(k: int):
        lost: list[str] = []
        value = _from_mat(_open_objects(
            _mat_keep_complex(typed[k], plain[k]), "x", lost, objects))
        if lost:
            raise Unsupported("object")
        return value

    objects = Objects(typed[0].astype(np.uint8).tobytes(), heap)
    return objects


def _opaque_variables(path: str) -> list[tuple[str, Any]]:
    """
    The name and value of each variable of a class scipy cannot read. Up to
    1.14, ``loadmat`` files them all under the name "None", so only the last
    is left; one file per variable keeps them apart.
    """
    import scipy.io
    found = []
    for _at, stream in _mat5_elements(path):
        value = scipy.io.loadmat(stream).get("None")
        if _opaque_class(value) is not None:
            raw = value.reshape(-1)[0]["s0"]
            found.append((raw.decode("ascii", "replace")
                          if isinstance(raw, bytes) else str(raw), value))
    return found


def _read_mat5(path: str, objects: bool = True) -> tuple[dict, list[str]]:
    """
    The variables of a version 5 file, as arrays of MATLAB's classes, and a
    warning per object that cannot be read. Without ``objects`` tables and the
    like count as unreadable: writing them back is not possible.
    """
    import warnings

    import scipy.io
    options = dict(squeeze_me=False, chars_as_strings=True)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        raw = scipy.io.loadmat(path, mat_dtype=True, **options)
    if any(issubclass(w.category, np.exceptions.ComplexWarning)
           for w in caught):
        # mat_dtype=True casts a complex array to real; take those as stored.
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            plain = scipy.io.loadmat(path, **options)
        raw = {k: _mat_keep_complex(v, plain[k]) for k, v in raw.items()
               if not k.startswith("__") or k == "__function_workspace__"}
    values: dict = {}
    skipped: list[str] = []
    found = _mat5_objects(path) if objects and (
        "__function_workspace__" in raw) else None
    variables: list[tuple[str, Any]] = []
    for k, v in raw.items():
        if k == "None" and _opaque_class(v) is not None:
            variables += _opaque_variables(path)
        elif not k.startswith("__"):
            variables.append((k, v))
    for k, v in variables:
        cls = _opaque_class(v)
        value = _open_objects(v, k, skipped, found)
        if cls is None or isinstance(value, _Decoded):
            values[k] = value
        else:
            skipped[-1] = (f"Variable '{k}' of class '{cls}' cannot be loaded "
                           f"and was skipped.")
    return values, skipped


def _mat_keep_complex(typed, plain):
    """``typed``, with the complex arrays anywhere in it taken from ``plain``."""
    if not isinstance(plain, np.ndarray):
        return typed
    if plain.dtype.kind == "c":
        return plain
    if plain.dtype == object or plain.dtype.names:
        for index in np.ndindex(plain.shape):
            if plain.dtype.names:
                for n in plain.dtype.names:
                    typed[index][n] = _mat_keep_complex(typed[index][n],
                                                        plain[index][n])
            else:
                typed[index] = _mat_keep_complex(typed[index], plain[index])
    return typed


def _from_mat(value):
    """What ``scipy.io.loadmat`` read, as the runtime represents it."""
    if isinstance(value, _Decoded):
        return value.value
    if isinstance(value, str):
        return value
    a = np.asarray(value)
    if a.dtype.kind == "U":
        rows = [str(s) for s in a.reshape(-1)]
        if len(rows) > 1:
            return CharMatrix(rows)
        return rows[0] if rows else ""
    if a.dtype.names:
        items = [Struct({n: _from_mat(e[n]) for n in a.dtype.names})
                 for e in a.reshape(-1, order="F")]
        if len(items) == 1:
            return items[0]
        out = _shaped(StructArray(items), a.shape)
        out.fields = tuple(a.dtype.names)
        return out
    if a.dtype == object:
        if a.size == 1 and a.item() is None:     # a struct with no fields
            return Struct()
        return _shaped(Cell([_from_mat(v) for v in a.reshape(-1, order="F")]),
                       a.shape)
    if a.size == 0:
        return _normalise(a)
    # loadmat(mat_dtype=True) gives each variable MATLAB's class: int8 stays
    # int8, a logical is bool.
    return _normalise(a)


def _shaped(out, shape):
    """A :class:`Cell` or :class:`StructArray` given ``shape``."""
    if not len(out):
        if shape != (0, 0):
            out.empty_dims = (shape[0], math.prod(shape[1:]))
    else:
        out.rows = shape[0]
        if len(shape) > 2:
            out.nd = tuple(shape)
    return out


def _struct_cells(value):
    """
    A file an older Evans wrote holds a struct array as a 1×n cell of
    structs: read it back as the struct array it was.
    """
    if isinstance(value, Struct):
        return Struct({k: _struct_cells(v) for k, v in value.items()})
    if isinstance(value, Cell):
        items = [_struct_cells(v) for v in value]
        if len(items) > 1 and value.rows == 1 \
                and all(isinstance(v, Struct) for v in items):
            return StructArray(items)
        return Cell(items, rows=value.rows) if items else value
    return value


#: How a version 5 file written by scipy alone (older Evans) begins; Evans now
#: puts its own text there.
_SCIPY_HEADER = b"MATLAB 5.0 MAT-file Platform:"


def _old_mat_file(path: str) -> bool:
    with open(path, "rb") as fh:
        return fh.read(len(_SCIPY_HEADER)) == _SCIPY_HEADER


def _write_mat5(path: str, data: dict) -> None:
    import scipy.io
    # Beside the old file, then in its place: a full disk part way must not
    # cost the data already there.
    with replacing(path) as part, open(part, "w+b") as fh:
        scipy.io.savemat(fh, data, oned_as="row", long_field_names=True)
        fh.seek(0)
        fh.write(f"MATLAB 5.0 MAT-file, Platform: Evans, Created on: "
                 f"{time.ctime()}".encode("ascii").ljust(116)[:116])


# ── saving figures ───────────────────────────────────────────────

def _export_figure(spec: FigureSpec, path: str, *, dpi: float | None = None,
                   append: bool = False) -> None:
    """
    Draw a figure off-screen and write it to ``path``, in the format its
    extension names.

    PDF and EPS — the formats for papers — are drawn with matplotlib on a
    white page (:mod:`.figure_mpl`), with no Qt needed. The rest go through
    the figure UI's ``export_figure(view, path)``, which draws it as the
    figure area does. ``dpi`` sets a picture's resolution, and ``append`` adds
    a frame to a GIF.
    """
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    ext = os.path.splitext(path)[1].lower().lstrip(".")
    if append and ext != "gif":
        raise MatlabError("exportgraphics: Evans appends to .gif files only.")
    if ext in ("pdf", "eps"):
        from . import figure_mpl
        figure_mpl.save(spec, path, dpi=dpi)
        return
    os.environ.setdefault("PYQTGRAPH_QT_LIB", "PySide6")
    try:
        from PySide6.QtWidgets import QApplication

        from ..ui.console import figure_view
    except ImportError as exc:
        raise MatlabError(f"Saving a figure needs the Qt interface "
                          f"({exc}).") from None
    _app = QApplication.instance() or QApplication(sys.argv[:1])  # noqa: F841
    view = figure_view.FigureView(spec)
    view.resize(800, 600)
    try:
        figure_view.export_figure(view, path, dpi=dpi,
                                  **({"append": True} if append else {}))
    except ValueError as exc:
        raise MatlabError(str(exc)) from None
    finally:
        view.deleteLater()


#: ``stepinfo``'s options, by name and MATLAB's short name.
_STEPINFO_OPTIONS = {"settlingtimethreshold": "settle", "st": "settle",
                     "risetimelimits": "rise", "rt": "rise"}


def _stepinfo_options(args):
    """``(the other arguments, {option: value})``."""
    args, options = list(args), {}
    i = next((k for k, a in enumerate(args) if isinstance(a, str)), None)
    if i is None:
        return args, options
    rest = args[i:]
    if len(rest) % 2:
        raise MatlabError("stepinfo: options come in name-value pairs.")
    for name, value in zip(rest[::2], rest[1::2], strict=True):
        key = _STEPINFO_OPTIONS.get(str(name).lower())
        if key is None:
            raise MatlabError(f"stepinfo: unknown option '{name}'. It takes "
                              f"'SettlingTimeThreshold' and "
                              f"'RiseTimeLimits'.")
        v = np.asarray(value, float).reshape(-1)
        if key == "settle":
            if v.size != 1 or not 0 < v[0] < 1:
                raise MatlabError("stepinfo: 'SettlingTimeThreshold' is a "
                                  "number between 0 and 1.")
            options[key] = float(v[0])
        else:
            if v.size != 2 or not 0 <= v[0] < v[1] <= 1:
                raise MatlabError("stepinfo: 'RiseTimeLimits' is [lower "
                                  "upper], with 0 <= lower < upper <= 1.")
            options[key] = (float(v[0]), float(v[1]))
    return args[:i], options


def _measure_step(info, t, y, final, initial, options) -> None:
    """
    Fill ``info`` from the samples, measured from ``initial`` to ``final``
    with the thresholds asked for.
    """
    from ..core.timeresp import crossing_time
    low, high = options.get("rise", (0.1, 0.9))
    band = options.get("settle", 0.02)
    between = options.get("between", False)      # a continuous response
    span = final - initial

    def reached(i: int, level: float) -> float:
        return crossing_time(t, y, level, i) if between and i else float(t[i])

    if not y.size or not np.isfinite(span) or span == 0:
        for name in ("RiseTime", "TransientTime", "SettlingTime",
                     "SettlingMin", "SettlingMax", "Overshoot",
                     "Undershoot"):
            info[name] = float("nan")
    else:
        done = (y - initial) / span          # 0 at the start, 1 at the end
        first = np.nonzero(done >= low - 1e-12)[0]
        last = np.nonzero(done >= high - 1e-12)[0]
        info["RiseTime"] = (reached(last[0], initial + high * span)
                            - reached(first[0], initial + low * span)
                            if first.size and last.size else float("nan"))
        risen = y[last[0]:] if last.size else y[-1:]
        info["SettlingMin"] = float(np.min(risen))
        info["SettlingMax"] = float(np.max(risen))
        info["Overshoot"] = max(0.0, 100.0 * float(np.max(done) - 1))
        info["Undershoot"] = max(0.0, -100.0 * float(np.min(done)))
        error = np.abs(y - final)

        def entered(limit: float) -> float:
            outside = np.nonzero(error > limit)[0]
            if not outside.size:
                return float(t[0])
            k = outside[-1] + 1
            if k >= t.size:
                return float("nan")
            return reached(k, final + math.copysign(limit, y[k - 1] - final))

        info["SettlingTime"] = entered(band * abs(span))
        info["TransientTime"] = entered(band * float(np.max(error)))
    k = int(np.argmax(np.abs(y - initial))) if y.size else 0
    if y.size:
        info["Peak"] = float(abs(y[k] - initial))
        info["PeakTime"] = float(t[k])
    info["SteadyState"] = float(final)


def _stepinfo_of_data(y, args, options):
    """``stepinfo(y)`` and ``stepinfo(y, t)``: each column of ``y`` (a row
    is one response) is one response, and gives one struct."""
    y = _as2d(np.asarray(y, float))
    if y.shape[0] == 1:
        y = y.reshape(-1, 1)
    if y.size == 0:
        raise MatlabError("stepinfo: The response Y must not be empty.")
    if len(args) > 3:
        raise MatlabError("Too many input arguments.", "MATLAB:TooManyInputs")
    t = np.asarray(args[0], float).reshape(-1) if args         else np.arange(y.shape[0], dtype=float)
    if t.size != y.shape[0]:
        raise MatlabError("stepinfo: The time vector T must have one "
                          "time for each sample of Y.")
    given = []                              # yfinal, then yinit
    for value in args[1:]:
        v = np.asarray(value, float).reshape(-1)
        if v.size not in (0, 1, y.shape[1]):
            raise MatlabError("stepinfo: YFINAL and YINIT must have one "
                              "value for each response.")
        given.append(np.broadcast_to(v, y.shape[1]) if v.size else None)
    finals = given[0] if given else None
    initials = given[1] if len(given) > 1 else None
    infos = []
    for k, col in enumerate(y.T):
        info = _matlab_stepinfo(Struct(api.stepinfo((t, col))), t, col)
        if options or finals is not None or initials is not None:
            _measure_step(info, t, col,
                          col[-1] if finals is None else float(finals[k]),
                          0.0 if initials is None else float(initials[k]),
                          options)
        infos.append(info)
    return infos[0] if len(infos) == 1 else StructArray(infos,
                                                        rows=len(infos))


def _matlab_stepinfo(info: Struct, t: np.ndarray, y: np.ndarray) -> Struct:
    """
    Align two fields with MATLAB's definitions.

    MATLAB's ``PeakTime`` is when ``|y|`` peaks even with no overshoot, and
    ``SettlingMin`` / ``SettlingMax`` are taken *after* the rise — not over
    the whole response, whose minimum is the zero it starts from.
    """
    if not y.size:
        return info
    k = int(np.argmax(np.abs(y)))
    if not np.isfinite(info.get("PeakTime", np.nan)):
        info["PeakTime"] = float(t[k])
        info["Peak"] = float(abs(y[k]))
    final = info.get("SteadyState", y[-1])
    if np.isfinite(final) and final != 0:
        # Signed: an undershoot heading the wrong way has not "risen".
        risen = np.nonzero(y * np.sign(final) >= 0.9 * abs(final))[0]
        if risen.size:
            tail = y[risen[0]:]
            info["SettlingMin"] = float(np.min(tail))
            info["SettlingMax"] = float(np.max(tail))
    return info


#: Properties tf/zpk/ss accept that change nothing Evans computes.
_COSMETIC_LTI = {"name", "inputname", "outputname", "statename", "notes",
                 "userdata", "inputunit", "outputunit", "stateunit",
                 "timeunit", "inputgroup", "outputgroup", "u", "y"}


def _function_arg(rt, f):
    """A function given by name (``fzero('sin', 3)``) as the function."""
    if isinstance(f, str):
        name = str(f).strip()
        if not re.fullmatch(r"[A-Za-z]\w*", name):
            raise MatlabError(f"'{name}' is not a function name.")
        return rt.lookup(name, rt.ns, rt.ns)
    return f


def _whole_run(run, sys, t):
    """
    ``(outputs, states)``, input by input, of ``run`` (python-control's step
    or impulse response) at the times ``t``. It starts at the first of them,
    so for times that are not a run from 0 the states go along as outputs.
    """
    from ..core.timeresp import _respond, from_zero
    if from_zero(sys, t) is None:
        resp = run(sys, T=t, return_x=True, squeeze=False)
        return np.asarray(resp.outputs), np.asarray(resp.states)
    G = to_ss(sys)
    n, ny = G.nstates, G.noutputs
    both = ctl.ss(G.A, G.B, np.vstack([G.C, np.eye(n)]),
                  np.vstack([G.D, np.zeros((n, G.ninputs))]), G.dt)
    y = _respond("step" if run is ctl.step_response else "impulse", both, t)[1]
    y = np.reshape(y, (ny + n, G.ninputs, t.size))
    return y[:ny], y[ny:]


def _state_model(name: str, sys):
    """``sys`` with its states as the outputs, for the third result."""
    if not isinstance(sys, ctl.StateSpace):
        raise MatlabError(f"{name}: the states X are only given for a "
                          f"state-space model (ss).")
    n = sys.nstates
    return ctl.ss(sys.A, sys.B, np.eye(n), np.zeros((n, sys.ninputs)), sys.dt)


def _need_lti(lib, name: str, sys) -> None:
    """MATLAB's error for a model function given something else."""
    if not _is_lti(sys):
        raise MatlabError(
            f"Undefined function '{name}' for input arguments of type "
            f"'{lib.f_class(sys)}'.", "MATLAB:UndefinedFunction")


def _need_system(name: str, args, systems) -> None:
    """A response plot given no model among its inputs."""
    if not args:
        raise MatlabError("Not enough input arguments.", "MATLAB:minrhs")
    if not systems:
        raise MatlabError(f"{name} needs a system.")


def _no_empty_model(name: str, args) -> None:
    if not args:
        raise MatlabError(
            f"{name}() with no inputs would be an empty model, which Evans "
            f"does not have. Give the model's data: see help {name}.")


def _static_gain(name: str, D):
    """``ss(D)`` and ``tf(D)``: a model with no states, ``y = D*u``."""
    if isinstance(D, (str, Str, StrArray, Cell, Struct, StructArray))             or _is_function(D):
        raise MatlabError(f"{name}: The gain must be a numeric matrix.")
    a = np.asarray(D)
    if a.ndim > 2 or a.size == 0:
        raise MatlabError(f"{name}: The gain must be a non-empty 2-D "
                          f"matrix.")
    if np.iscomplexobj(a):
        raise MatlabError(f"{name}: Evans models have real coefficients.")
    a = np.atleast_2d(a.astype(float))
    return ctl.ss(np.zeros((0, 0)), np.zeros((0, a.shape[1])),
                  np.zeros((a.shape[0], 0)), a)


def _lti_args(fn: str, args) -> tuple[list, object]:
    """
    Split ``tf/zpk/ss(..., Ts, 'Name', value, ...)`` into the positional
    arguments and the sample time.

    A delay property is refused rather than dropped: Evans has no exact
    delay, and quietly reading ``'InputDelay', 2`` as ``Ts = 2`` built a
    discrete model nobody asked for.
    """
    positional = []
    for i, a in enumerate(args):
        if isinstance(a, str):
            options = list(args[i:])
            break
        positional.append(a)
    else:
        options = []
    if len(options) % 2:
        raise MatlabError(f"{fn}: properties come in name-value pairs; "
                          f"{options[-1]!r} has no value.")
    dt = None
    for name, value in zip(options[::2], options[1::2], strict=False):
        key = name.lower()
        if key in ("inputdelay", "outputdelay", "iodelay"):
            delay = np.asarray(value, float)
            if np.any(delay != 0):
                T = _number(float(np.max(delay)))
                raise MatlabError(
                    f"{fn}: Evans has no exact time delays yet, so "
                    f"'{name}' cannot be kept. Approximate the delay "
                    f"instead: multiply by pade({T}, 3) for e^(-{T}s).")
        elif key == "ts":
            dt = value
        elif key == "variable":
            if str(value) not in ("s", "z", "p"):
                raise MatlabError(f"{fn}: 'Variable', {value!r} is not "
                                  f"supported; write the model in s, p "
                                  f"or z.")
        elif key not in _COSMETIC_LTI:
            raise MatlabError(f"{fn}: unknown property '{name}'.")
    return positional, dt


_MISSING = object()


class _InPlace:
    """What ``set(G, ...)`` with no output returns: the changed model."""

    def __init__(self, sys) -> None:
        self.sys = sys


def _lti_property_names(sys) -> list[str]:
    """The properties ``get(G)`` lists, in MATLAB's order."""
    if isinstance(sys, ctl.StateSpace):
        names = ["A", "B", "C", "D", "E", "Scaling", "StateName",
                 "StateUnit"]
    else:
        names = ["Numerator", "Denominator", "Variable", "IODelay"]
    names += ["InputDelay", "OutputDelay", "Ts", "TimeUnit", "InputName",
              "OutputName", "Name", "Notes", "UserData"]
    return [n for n in names if _lti_property(sys, n) is not _MISSING]


_ZPK_NAMES = ("Z", "P", "K", "z", "p", "k")
#: Short names of model properties.
_LTI_SHORT = {"num": "Numerator", "den": "Denominator", "u": "InputName",
              "y": "OutputName"}


def _lti_property(sys, name: str):
    """``G.Numerator``, ``G.Ts``, ``P.A`` ...: MATLAB's properties of a
    model, read-only here. ``_MISSING`` when ``name`` is none of them."""
    dt = sys.dt
    name = _LTI_SHORT.get(name, name)
    if name == "Ts":
        return -1 if dt is True else float(dt) if dt else 0
    if name == "TimeUnit":
        return "seconds"
    if name == "Variable":
        return "z" if dt else "s"
    if name in ("InputDelay", "IODelay"):
        return np.zeros((sys.ninputs, 1)) if name == "InputDelay" else \
            np.zeros((sys.noutputs, sys.ninputs))
    if name == "OutputDelay":
        return np.zeros((sys.noutputs, 1))
    if name in ("Name", "Notes", "UserData"):
        return "" if name == "Name" else np.zeros((0, 0))
    if name in ("InputName", "OutputName", "StateName"):
        labels = {"InputName": sys.input_labels,
                  "OutputName": sys.output_labels,
                  "StateName": getattr(sys, "state_labels", None) or []}[name]
        # python-control's own defaults (u[0], y[0], x[0]) are no name.
        names = ["" if re.fullmatch(r"[uyx]\[\d+\]", str(k)) else str(k)
                 for k in labels]
        return Cell(names, rows=max(len(names), 1))
    if isinstance(sys, ctl.StateSpace):
        if name in ("A", "B", "C", "D"):
            return _normalise(np.asarray(getattr(sys, name), float))
        if name == "E":
            return np.zeros((0, 0))
    if isinstance(sys, ctl.TransferFunction) and name in _ZPK_NAMES:
        # zpk models are kept as transfer functions, so every one has these.
        rows, cols = sys.noutputs, sys.ninputs
        parts = [[sys[i, j] if rows * cols > 1 else sys for j in range(cols)]
                 for i in range(rows)]
        if name in "Kk":
            return _normalise(np.array([[float(np.real(_zpk_gain(g))) for g in row]
                                        for row in parts]))
        roots = api.zero if name in "Zz" else api.pole
        return Cell([np.asarray(roots(parts[i][j])).reshape(-1, 1)
                     for j in range(cols) for i in range(rows)], rows=rows)
    if isinstance(sys, ctl.TransferFunction) and name in ("Numerator",
                                                          "Denominator"):
        rows, cols = sys.noutputs, sys.ninputs
        out = []
        for j in range(cols):
            for i in range(rows):
                num = np.asarray(sys.num[i][j], float)
                den = np.asarray(sys.den[i][j], float)
                if name == "Numerator":
                    num = np.concatenate([np.zeros(max(len(den) - len(num),
                                                       0)), num])
                out.append(num if name == "Numerator" else den)
        return Cell(out, rows=rows)
    return _MISSING


def _lti_canonical(name: str) -> str:
    """A property name in any letter case: ``'ts'`` is ``Ts``."""
    known = ("Ts", "Numerator", "Denominator", "Variable", "TimeUnit", "A",
             "B", "C", "D", "E", "InputDelay", "OutputDelay", "IODelay",
             "InputName", "OutputName", "StateName", "Name", "Notes",
             "UserData")
    low = name.lower()
    exact = next((k for k in known if k.lower() == low), None)
    starts = [k for k in known if k.lower().startswith(low)]
    return exact or (starts[0] if len(starts) == 1 and len(low) > 1
                     else name)


def _lti_set(sys, name: str, value):
    """A copy of model ``sys`` with property ``name`` set (``G.Ts = 0.1``,
    ``set(G, 'A', ...)``). Models are values: the original is unchanged."""
    name = _lti_canonical(_LTI_SHORT.get(
        name, name.upper() if name in _ZPK_NAMES else name))
    gain = next((g for g in ("Kp", "Ki", "Kd", "Tf")
                 if g.lower() == name.lower()), None)
    if gain and hasattr(sys, "Kp"):
        return _pid_set(sys, gain, value)
    out = _lti_set_core(sys, name, value)
    if out is not sys and name not in ("InputName", "OutputName",
                                       "StateName"):
        # The model keeps the names it had (when the sizes still agree).
        for attr, n in (("input_labels", out.ninputs),
                        ("output_labels", out.noutputs)):
            old = list(getattr(sys, attr))
            if len(old) == n:
                setattr(out, attr, old)
        if (isinstance(out, ctl.StateSpace) and isinstance(sys, ctl.StateSpace)
                and out.nstates == sys.nstates):
            out.state_labels = list(sys.state_labels)
    return out


def _pid_set(sys, name: str, value):
    """``C.Kp = 5``: the PID rebuilt with that gain changed."""
    from .api import pid
    given = np.asarray(value)
    if given.size != 1 or given.dtype.kind not in "biuf" \
            or not np.isfinite(float(given.reshape(-1)[0])):
        raise MatlabError(f"The value of '{name}' must be a finite number.")
    gains = {g: getattr(sys, g) for g in ("Kp", "Ki", "Kd", "Tf")}
    gains[name] = float(given.reshape(-1)[0])
    if gains["Tf"] < 0:
        raise MatlabError("Tf must not be negative.")
    args = [gains[g] for g in ("Kp", "Ki", "Kd", "Tf")]
    method = getattr(sys, "_evans_pid_method", None)
    if method:                      # a trapezoidal PID stays one
        from .api import c2d
        out = c2d(pid(*args), float(sys.dt), method)
    else:
        if sys.dt:
            args.append(-1 if sys.dt is True else float(sys.dt))
        out = pid(*args)
    for attr in ("input_labels", "output_labels"):
        setattr(out, attr, list(getattr(sys, attr)))
    return out


def _lti_names(value, n: int, name: str) -> list[str]:
    """A name list for ``n`` signals: a char row (one signal), or a cell of
    char vectors."""
    if isinstance(value, Cell):
        items = [_as_text(v) for v in value]
    else:
        items = [_as_text(value)]
    if len(items) != n:
        raise MatlabError(f"The value of '{name}' must be a cell array of "
                          f"{n} character vector{'s' if n != 1 else ''} "
                          f"(one per {'state' if name == 'StateName' else 'channel'}), "
                          f"not {len(items)}.")
    twice = next((t for k, t in enumerate(items) if t and t in items[:k]), None)
    if twice:
        raise MatlabError(f"'{name}': in Evans every name must be different, "
                          f"and '{twice}' is there twice.")
    return items


def _lti_set_core(sys, name: str, value):
    dt = sys.dt
    if name in ("InputName", "OutputName", "StateName"):
        if name == "StateName" and not isinstance(sys, ctl.StateSpace):
            raise MatlabError("A transfer function has no states: "
                              "'StateName' applies to ss models.")
        n = {"InputName": sys.ninputs, "OutputName": sys.noutputs,
             "StateName": getattr(sys, "nstates", 0)}[name]
        names = _lti_names(value, n, name)
        new = copy.deepcopy(sys)
        attr = {"InputName": "input_labels", "OutputName": "output_labels",
                "StateName": "state_labels"}[name]
        # An empty name goes back to python-control's default label.
        default = {"InputName": "u", "OutputName": "y", "StateName": "x"}[name]
        setattr(new, attr, [t if t else f"{default}[{k}]"
                            for k, t in enumerate(names)])
        return new
    if name == "Ts":
        ts = float(_scalar_of(value))
        if ts < 0 and ts != -1:
            raise MatlabError("Ts must be a nonnegative number, or -1 for "
                              "an unspecified sample time.")
        dt = ts if ts > 0 else (-1 if ts == -1 else 0)
        if isinstance(sys, ctl.StateSpace):
            return ctl.StateSpace(sys.A, sys.B, sys.C, sys.D, dt)
        return ctl.TransferFunction(sys.num, sys.den, dt)
    if isinstance(sys, ctl.StateSpace) and name in ("A", "B", "C", "D"):
        from .api import _real
        value = _real(value, name)
        mats = {k: np.atleast_2d(np.asarray(getattr(sys, k), float))
                for k in "ABCD"}
        mats[name] = np.atleast_2d(np.asarray(value, float))
        try:
            return ctl.StateSpace(mats["A"], mats["B"], mats["C"], mats["D"],
                                  dt)
        except (ValueError, TypeError) as exc:
            raise MatlabError(f"Invalid value for {name}: {exc}") from None
    if isinstance(sys, ctl.TransferFunction) and name in ("Numerator",
                                                          "Denominator"):
        if sys.noutputs * sys.ninputs != 1:
            ny, nu = sys.noutputs, sys.ninputs
            if not isinstance(value, Cell) or len(value) != ny * nu or \
                    value.rows != ny:
                raise MatlabError(f"{name} of a {ny}-by-{nu} model must be "
                                  f"a {ny}-by-{nu} cell array of row "
                                  f"vectors.")
            num = [[np.asarray(sys.num[i][j], float) for j in range(nu)]
                   for i in range(ny)]
            den = [[np.asarray(sys.den[i][j], float) for j in range(nu)]
                   for i in range(ny)]
            table = num if name == "Numerator" else den
            for k, item in enumerate(value):
                i, j = k % ny, k // ny
                table[i][j] = np.atleast_1d(
                    np.asarray(item, float)).reshape(-1)
                if name == "Denominator" and not np.any(table[i][j]):
                    raise MatlabError("The denominator must not be all "
                                      "zeros.")
            return ctl.TransferFunction(num, den, dt)
        coef = list(value)[0] if isinstance(value, Cell) else value
        coef = np.atleast_1d(np.asarray(coef, float)).reshape(-1)
        num, den = (coef, sys.den[0][0]) if name == "Numerator" else (
            sys.num[0][0], coef)
        if not np.any(den):
            raise MatlabError("The denominator must not be all zeros.")
        return ctl.TransferFunction(num, den, dt)
    if isinstance(sys, ctl.TransferFunction) and name in ("Z", "P", "K") \
            and sys.noutputs * sys.ninputs == 1:
        value = list(value)[0] if isinstance(value, Cell) else value
        parts = {k: _lti_property(sys, k) for k in "ZPK"}
        z, p = (np.asarray(list(parts[k])[0], complex).reshape(-1) for k in "ZP")
        new = np.atleast_1d(np.asarray(value, complex)).reshape(-1)
        if name == "K":
            return api.zpk(z, p, float(_scalar_of(value)), dt or None)
        return api.zpk(new if name == "Z" else z, new if name == "P" else p,
                       float(_scalar_of(parts["K"])), dt or None)
    if name in ("TimeUnit",) and _as_text(value) == "seconds":
        return sys
    if _lti_property(sys, name) is _MISSING:
        raise MatlabError(f"Invalid property name '{name}' for a "
                          f"{'tf' if isinstance(sys, ctl.TransferFunction) else 'ss'}"
                          f" model.")
    raise MatlabError(f"Setting the property '{name}' is not supported in "
                      f"Evans yet.")


def _lti_transpose(sys, conjugate: bool):
    """
    ``sys.'`` swaps the inputs and outputs of a model; ``sys'`` also
    replaces ``s`` by ``-s`` (``z`` by ``1/z`` for a discrete model), the
    adjoint ``G(-s).'``: ``1/(s+1)'`` is ``1/(1-s)``.
    """
    dt = sys.dt
    if isinstance(sys, ctl.StateSpace):
        A, B, C, D = (np.asarray(m, float).T for m in (sys.A, sys.B, sys.C,
                                                       sys.D))
        if not conjugate:
            return ctl.ss(A, C, B, D, dt)
        if dt:
            raise MatlabError("The ' operator of a discrete state-space "
                              "model is not supported in Evans; convert "
                              "with tf first.")
        return ctl.ss(-A, C, -B, D, dt)
    if not isinstance(sys, ctl.TransferFunction):
        raise MatlabError("Transpose is not supported for this kind of "
                          "model.")
    num, den = [], []
    for j in range(sys.ninputs):
        nrow, drow = [], []
        for i in range(sys.noutputs):
            n = np.asarray(sys.num[i][j], float)
            d = np.asarray(sys.den[i][j], float)
            if conjugate and not dt:
                n = n * (-1.0) ** np.arange(len(n) - 1, -1, -1)
                d = d * (-1.0) ** np.arange(len(d) - 1, -1, -1)
            elif conjugate:
                gap = (len(d) - 1) - (len(n) - 1)
                n, d = n[::-1], d[::-1]
                n = np.concatenate([n, np.zeros(max(gap, 0))])
                d = np.concatenate([d, np.zeros(max(-gap, 0))])
            nrow.append(n)
            drow.append(d)
        num.append(nrow)
        den.append(drow)
    return ctl.tf(num, den, dt)


def lti_equal(a, b) -> bool:
    """``a == b`` and ``isequal(a, b)`` of two models: the same kind, size
    and sample time, and the same coefficients (or matrices)."""
    if type(a) is not type(b) or (a.ninputs, a.noutputs) != (
            b.ninputs, b.noutputs) or a.dt != b.dt:
        return False
    if isinstance(a, ctl.StateSpace):
        return all(np.array_equal(np.asarray(x), np.asarray(y))
                   for x, y in ((a.A, b.A), (a.B, b.B), (a.C, b.C),
                                (a.D, b.D)))
    if isinstance(a, ctl.TransferFunction):
        def trim(p):
            return np.trim_zeros(np.asarray(p, float), "f")
        return all(np.array_equal(trim(x), trim(y))
                   for i in range(a.noutputs) for j in range(a.ninputs)
                   for x, y in ((a.num[i][j], b.num[i][j]),
                                (a.den[i][j], b.den[i][j])))
    return a is b


def _check_count(v: np.ndarray, idx) -> None:
    """``A(I) = X`` needs a scalar ``X`` or one value for each index."""
    if v.size != 1 and v.size != np.size(idx):
        raise MatlabError("Unable to perform assignment because the left and "
                          "right sides have a different number of elements.",
                          "MATLAB:subsassignnumelmismatch")


def _real_if_exact(a: np.ndarray) -> np.ndarray:
    """A complex result whose imaginary part is rounding noise, as real."""
    if np.iscomplexobj(a) and np.all(
            np.abs(a.imag) <= 1e-12 * max(1.0, float(np.max(np.abs(a))))):
        return a.real
    return a


def _cell_tf(num, den, dt):
    """``tf({n11 n12; n21 n22}, {d11 d12; d21 d22})``: a MIMO model, the
    cell ``(i, j)`` holding the polynomials of output i from input j. A
    plain vector on one side is used for every entry."""
    shape = (num if isinstance(num, Cell) else den).dims
    for what, c in (("numerator", num), ("denominator", den)):
        if isinstance(c, Cell) and c.dims != shape:
            raise MatlabError("tf: The numerator and denominator cell "
                              "arrays must have the same size.")
        if isinstance(c, Cell) and (c.nd is not None or not len(c)):
            raise MatlabError(f"tf: The {what} cell array must be a "
                              f"non-empty 2-D array of row vectors.")

    def entry(c, i, j):
        v = c[i + j * shape[0]] if isinstance(c, Cell) else c
        if isinstance(v, (Cell, Struct, StructArray, str)) or _is_function(
                v) or np.size(v) == 0:
            raise MatlabError("tf: Each cell must hold a non-empty "
                              "numeric row vector of coefficients.")
        return _poly_arg(v)

    rows = [[entry(num, i, j) for j in range(shape[1])]
            for i in range(shape[0])]
    cols = [[entry(den, i, j) for j in range(shape[1])]
            for i in range(shape[0])]
    return api.tf(rows, cols, dt)


def _expand_siso_model(a, b):
    """
    ``G + M`` and ``G - M`` with a SISO model ``G`` and a numeric matrix
    ``M``: ``G`` is expanded like a scalar to ``M``'s size, as MATLAB does.
    Done here because python-control only expands from 0.10.2 on.
    """
    def expand(g, shape):
        p, m = shape
        if isinstance(g, ctl.TransferFunction):
            num, den = g.num[0][0], g.den[0][0]
            return ctl.TransferFunction([[num] * m for _ in range(p)],
                                        [[den] * m for _ in range(p)], g.dt)
        return ctl.StateSpace(g.A, g.B @ np.ones((1, m)),
                              np.ones((p, 1)) @ g.C,
                              g.D @ np.ones((1, m)) * np.ones((p, 1)), g.dt)

    def matrix(x):
        return isinstance(x, np.ndarray) and x.ndim in (1, 2) \
            and x.size > 1 \
            and np.issubdtype(x.dtype, np.number)

    def siso(x):
        return isinstance(x, (ctl.TransferFunction, ctl.StateSpace)) \
            and x.ninputs == 1 and x.noutputs == 1

    def static(m, like):
        # The matrix as a static model of the same kind, so numpy never
        # takes the model for an array element.
        m = np.atleast_2d(np.asarray(m, float))
        p, n = m.shape
        if isinstance(like, ctl.TransferFunction):
            return ctl.TransferFunction(
                [[[m[i, j]] for j in range(n)] for i in range(p)],
                [[[1.0]] * n for _ in range(p)], like.dt)
        return ctl.StateSpace(np.zeros((0, 0)), np.zeros((0, n)),
                              np.zeros((p, 0)), m, like.dt)

    if siso(a) and matrix(b):
        return expand(a, np.atleast_2d(b).shape), static(b, a)
    if siso(b) and matrix(a):
        return static(a, b), expand(b, np.atleast_2d(a).shape)
    return a, b


def _to_tf(sys):
    """``tf(sys)``; a MIMO state-space model is converted entry by entry,
    which needs no extra library."""
    from ..core.tf_utils import ss_to_tf
    if isinstance(sys, ctl.StateSpace) and sys.ninputs * sys.noutputs > 1:
        A, B, C, D = (np.asarray(m, float) for m in (sys.A, sys.B, sys.C,
                                                     sys.D))
        num, den = [], []
        for i in range(sys.noutputs):
            nrow, drow = [], []
            for j in range(sys.ninputs):
                g = ss_to_tf(ctl.ss(A, B[:, j:j + 1], C[i:i + 1, :],
                                    D[i:i + 1, j:j + 1], sys.dt))
                nrow.append(np.asarray(g.num[0][0], float))
                drow.append(np.asarray(g.den[0][0], float))
            num.append(nrow)
            den.append(drow)
        return ctl.tf(num, den, sys.dt)
    return ss_to_tf(sys) if isinstance(sys, ctl.StateSpace) else ctl.tf(sys)


def _poly_arg(x):
    if np.iscomplexobj(x):
        raise MatlabError("tf: Evans models have real coefficients; a "
                          "complex numerator or denominator is not "
                          "supported.")
    if _is_number(x):
        return [x]
    return np.asarray(x).reshape(-1)


def _zpk_gain(sys) -> float:
    G = _to_tf(sys)
    num = np.trim_zeros(np.asarray(G.num[0][0], float), "f")
    den = np.trim_zeros(np.asarray(G.den[0][0], float), "f")
    return float(num[0] / den[0]) if num.size and den.size else 0.0


def _apply_options(spec: FigureSpec, options: PlotOptions,
                   systems=None) -> None:
    title = options.get("Title")
    if isinstance(title, str) and title and title not in (
            "Bode Diagram", "Step Response"):
        spec.title = title
    if systems and spec.kind == "bode" and str(
            options.get("PhaseMatching", "off")).lower() == "on":
        phases = spec.extra.get("phase", [])
        for k, (omega, degrees, label) in enumerate(phases):
            if k < len(systems):
                phases[k] = (omega, _match_phase(systems[k], omega, degrees,
                                                 options), label)
    for key in ("XLim", "YLim"):
        value = options.get(key)
        if value is not None and _numel(value) >= 2:
            lims = np.asarray(value, float).reshape(-1)
            spec.extra[key.lower()] = (lims[0], lims[1])


def _match_phase(sys, omega, degrees, options: PlotOptions) -> np.ndarray:
    """
    MATLAB's PhaseMatching: shift the phase curve by whole turns so that at
    ``PhaseMatchingFreq`` it lies closest to ``PhaseMatchingValue``.

    The phase at that frequency is found by continuing the curve down to it
    — not by evaluating ``angle(G(jw))`` there, which would be wrapped and
    could sit a turn away from the curve actually drawn.
    """
    omega = np.asarray(omega, float)
    degrees = np.asarray(degrees, float)
    w0 = float(options.get("PhaseMatchingFreq", 0.0) or 0.0)
    target = float(options.get("PhaseMatchingValue", 0.0) or 0.0)
    if not omega.size:
        return degrees
    if w0 <= 0:
        w0 = float(omega[0])
    lo = min(w0, float(omega[0]))
    bridge = np.logspace(np.log10(lo), np.log10(float(omega[0])), 200)
    response = np.array([complex(sys(1j * w)) for w in bridge])
    path = np.degrees(np.unwrap(np.angle(response)))
    # Join the bridge onto the plotted curve at its first point.
    path += degrees[0] - path[-1]
    at_w0 = float(np.interp(np.log10(w0), np.log10(bridge), path)) \
        if w0 < omega[0] else float(np.interp(np.log10(w0), np.log10(omega),
                                              degrees))
    turns = round((target - at_w0) / 360.0)
    return degrees + 360.0 * turns


#: (``%.d``, a point with no digits, is a precision of 0.)
_SPEC = re.compile(r"%(?P<flags>[-+ 0#]*)(?P<width>\d+|\*)?"
                   r"(?:\.(?P<prec>\d+|\*|))?(?:hh|h|ll|l)?"
                   r"(?P<conv>[diouxXfeEgGcs%])")
_ESCAPES = {"n": "\n", "t": "\t", "\\": "\\", "r": "\r", "a": "\a",
            "b": "\b", "f": "\f", "v": "\v", "'": "'", '"': '"'}


def _escape(m: re.Match) -> str:
    body = m.group(1)
    if body[0] == "x" and len(body) > 1:
        return chr(int(body[1:], 16))           # \x41
    if body[0] in "01234567":
        return chr(int(body, 8))                # \101
    return _ESCAPES.get(body, "\\" + body)


def _escapes(text: str) -> str:
    return re.sub(r"\\(x[0-9a-fA-F]{1,2}|[0-7]{1,3}|.)", _escape, text,
                  flags=re.S)


def _cum_extreme(pick):
    """A running maximum/minimum along ``axis``; NaN is skipped, a leading
    NaN stays NaN until a number comes (MATLAB's ``cummax``)."""
    fn = np.fmax if pick is np.maximum else np.fmin

    def run(a, axis=-1):
        a = np.asarray(a)
        if a.dtype.kind not in "biufc":
            raise MatlabError("Invalid data type. Argument must be numeric "
                              "or logical.", "Evans:invalidInputType")
        if a.ndim == 0:
            return a
        return fn.accumulate(a, axis=axis)
    return run


def _nan_flags(name: str, other, dim, flags: tuple):
    """``max``/``min`` option text: ``'omitnan'`` is what they do by
    default, ``'includenan'`` lets a NaN win. Returns ``other``, ``dim``
    with the options taken out, and whether NaN is included."""
    words = ("omitnan", "includenan", "omitmissing", "includemissing")
    given = [a for a in (other, dim, *flags) if isinstance(a, str)
             and a.lower() in words]
    include = False
    for g in given:                     # the last one wins
        include = g.lower() in ("includenan", "includemissing")
    if isinstance(other, str) and other in given:
        other = None
    if isinstance(dim, str) and dim in given:
        dim = None
    return other, dim, include


def _mat2str_number(v, precision) -> str:
    """One number of ``mat2str``: ``Inf`` and ``NaN`` as MATLAB spells
    them, a complex one as ``1+2i``."""
    if isinstance(v, (complex, np.complexfloating)):
        im = _mat2str_number(v.imag, precision)
        sign = "" if im.startswith("-") else "+"
        return f"{_mat2str_number(v.real, precision)}{sign}{im}i"
    v = float(v)
    if math.isnan(v):
        return "NaN"
    if math.isinf(v):
        return "Inf" if v > 0 else "-Inf"
    return f"{v:.{precision}g}"


def _sprintf(fmt: str, args: tuple) -> str:
    """MATLAB's sprintf: escapes, vector arguments, and format recycling."""
    fmt = _escapes(fmt)
    values: list = []
    for a in args:
        if isinstance(a, str):
            values.append(a)
        elif isinstance(a, CharMatrix):
            # A char array is read down its columns, as one text.
            values.append("".join(ch for col in zip(*a.rows, strict=True) for ch in col))
        elif isinstance(a, (Cell, list, tuple)):
            values.extend(a)
        elif isinstance(a, np.ndarray):
            values.extend(_scalar(v) for v in a.reshape(-1, order="F"))
        else:
            values.append(_scalar(a) if isinstance(a, (float, np.generic))
                          else a)
    if all(isinstance(v, str) and not v and not isinstance(v, Str)
           for v in values):
        values = []                 # '' holds nothing, just as [] does
    specs = [m for m in _SPEC.finditer(fmt) if m.group("conv") != "%"]
    if not specs:
        return fmt.replace("%%", "%")
    out: list[str] = []
    pos = 0
    first = True
    while first or pos < len(values):
        first = False
        last = 0
        for m in _SPEC.finditer(fmt):
            out.append(fmt[last:m.start()])
            last = m.end()
            flags_extra = ""
            if m.group("conv") == "%":
                out.append("%")
                continue
            if pos >= len(values):
                if values or pos > 0:
                    return "".join(out)
                if args:            # only empty ones: sprintf('a%db', []) is ab
                    continue
                last = len(fmt)     # no data at all: the text before the first
                out.append("")
                break
            width, prec = m.group("width"), m.group("prec")
            for star in range(2):
                # '%*d' and '%.*f' take the width or the precision from the
                # arguments, ahead of the value.
                if (width, prec)[star] != "*":
                    continue
                if pos + 1 >= len(values) or isinstance(values[pos], str):
                    return "".join(out)
                n = int(values[pos])
                pos += 1
                if star == 0:
                    width = str(abs(n))
                    flags_extra = "-" if n < 0 else ""
                else:
                    prec = str(n) if n >= 0 else None
            if (m.group("conv") in "diouxXfeEgG"
                    and isinstance(values[pos], str)
                    and not isinstance(values[pos], Str) and values[pos]):
                # A number conversion takes a char array one character at
                # a time, as its code: sprintf('%d', 'ab') is '9798'.
                values[pos:pos + 1] = [float(ord(c)) for c in values[pos]]
            out.append(_convert(m, values[pos], width, prec,
                                flags_extra))
            pos += 1
        else:
            out.append(fmt[last:])
            continue
    return "".join(out)


def _convert(m: re.Match, value, width=None, prec=None,
             flags_extra: str = "") -> str:
    flags = (m.group("flags") or "") + flags_extra
    width = (m.group("width") if width is None else width) or ""
    prec = m.group("prec") if prec is None else prec
    if width == "*":
        width = ""
    if prec == "*":
        prec = None
    if prec == "":
        prec = "0"
    conv = m.group("conv")
    head = "%" + flags + width
    if conv == "s":
        if isinstance(value, str):
            text = value
        elif (_is_number(value) and not isinstance(value, complex)
                and float(value).is_integer() and 0 <= float(value) < 0x110000):
            text = chr(int(value))           # sprintf('%s', 65) is 'A'
        elif (_is_number(value) and not isinstance(value, complex)
                and math.isfinite(value) and not float(value).is_integer()):
            # A number that is no character is written with %e instead.
            return (head + (f".{prec}" if prec else "") + "e") % value
        else:
            text = _num2str(value, None)
        return (head + (f".{prec}" if prec else "") + "s") % text
    if conv == "c":
        text = value if isinstance(value, str) else chr(int(value))
        return (head + "s") % text
    if isinstance(value, str):
        return value
    if isinstance(value, (bool, np.bool_)):
        value = int(value)
    if isinstance(value, complex):
        value = value.real
    if not math.isfinite(value):
        # MATLAB writes Inf and NaN as such (C's printf says inf and nan),
        # padded with blanks only, even under the 0 flag.
        text = "NaN" if math.isnan(value) else "Inf" if value > 0 else "-Inf"
        if "+" in flags and text == "Inf":
            text = "+Inf"
        return ("%" + flags.replace("0", "").replace("+", "").replace(
            " ", "") + width + "s") % text
    if conv in "diouxX":
        if float(value).is_integer() and math.isfinite(value):
            code = "d" if conv in "diu" else conv
            if conv == "o" and "#" in flags:
                # C's '#' on %o is a leading 0 (Python writes 0o).
                digits = (head.replace("#", "") + (f".{prec}" if prec else "")
                          + "o") % int(value)
                return digits if digits.lstrip().startswith("0") else (
                    digits.replace(digits.lstrip(), "0" + digits.lstrip(), 1)
                    if digits == digits.lstrip() else digits)
            return (head + (f".{prec}" if prec else "") + code) % int(value)
        return (head + (f".{prec}" if prec else "") + "e") % float(value)
    return (head + (f".{prec}" if prec else "") + conv) % float(value)


def _num2str_matrix(a: np.ndarray, negative_pad: bool = True):
    """
    ``num2str`` of a matrix (or a row of non-integers): every column gets
    the same width, then the blank columns common to all rows are dropped.
    ``[1.5 2.25; 3 4]`` is ``['1.5        2.25'; '  3           4']``.
    """
    finite = np.abs(a[np.isfinite(a)])
    top = float(finite.max()) if finite.size else 0.0
    neg = bool(np.any(a < 0))
    whole = bool(np.all(np.isfinite(a))) and bool(np.all(a == np.fix(a)))
    if whole:
        digits = int(math.floor(math.log10(top))) + 1 if top else 1
        width = digits + 2 + (1 if neg and negative_pad else 0)

        def cell(v):
            return f"{int(v):>{width}d}"
    else:
        ndgt = int(math.floor(math.log10(top))) if top else 0
        ndgt = min(max(ndgt + 5, 5), 16)
        width = ndgt + 7 + (1 if neg else 0)

        def cell(v):
            if math.isnan(v):
                return "NaN".rjust(width)
            if math.isinf(v):
                return ("Inf" if v > 0 else "-Inf").rjust(width)
            return f"{v:.{ndgt}g}".rjust(width)
    rows = ["".join(cell(float(v)) for v in row) for row in a]
    lead = min(len(r) - len(r.lstrip(" ")) for r in rows)
    rows = [r[lead:] for r in rows]
    tail = min(len(r) - len(r.rstrip(" ")) for r in rows)
    rows = [r[:len(r) - tail] if tail else r for r in rows]
    return rows[0] if len(rows) == 1 else CharMatrix(rows)


def _num2str(v, spec) -> str:
    if isinstance(v, np.generic):
        v = v.item()
    if isinstance(v, str):
        return v
    if isinstance(v, (bool,)):
        return "1" if v else "0"
    if type(v) is int and spec is None:
        return str(v)
    if isinstance(v, complex):
        sign = "+" if v.imag >= 0 else "-"
        return f"{_num2str(v.real, spec)}{sign}{_num2str(abs(v.imag), spec)}i"
    v = float(v)
    if math.isnan(v):
        return "NaN"
    if math.isinf(v):
        return "Inf" if v > 0 else "-Inf"
    if spec is not None:
        return f"{v:.{int(spec)}g}"
    if v.is_integer():
        return str(int(v))
    digits = max(int(math.floor(math.log10(abs(v)))) + 5, 5) if v else 5
    return f"{v:.{digits}g}"


# ──────────────────────────────────────────────────────────────
#  Symbolic maths
# ──────────────────────────────────────────────────────────────
# Imported last because :mod:`.symbolic` builds on this module's types.

from . import symbolic as _symbolic  # noqa: E402
from . import symbolic_calculus as _calculus  # noqa: E402


def _either(numeric, impl, counts_outputs: bool = False):
    """The numeric function, unless an argument is symbolic."""
    @functools.wraps(numeric)
    def method(self, *args, **kwargs):
        if any(_is_sym(a) for a in args):
            if not counts_outputs:
                kwargs.pop("nargout", None)
            return impl(self.rt, *args, **kwargs)
        return numeric(self, *args, **kwargs)
    return method


def _only(impl, counts_outputs: bool):
    """A function only the symbolic side has."""
    def method(self, *args, **kwargs):
        return impl(self.rt, *args, **kwargs)
    method.__doc__ = impl.__doc__
    if counts_outputs:
        _nargout(method)
    return method


for _name, _impl in {**_symbolic.OVERLOADS, **_calculus.OVERLOADS}.items():
    _numeric = getattr(_Library, _lib_attr(_name))
    _made = _either(_numeric, _impl, _name in _calculus.COUNTS_OUTPUTS)
    setattr(_Library, _lib_attr(_name), _made)
for _name, _impl in {**_symbolic.NEW, **_calculus.NEW}.items():
    if _name in _calculus.ASSUMING:
        _impl = _calculus.assuming(_name, _impl)
    if _name == "double":                  # numbers are TypesLibrary's
        setattr(_Library, _lib_attr(_name),
                _either(getattr(_Library, _lib_attr(_name)), _impl))
        continue
    setattr(_Library, _lib_attr(_name),
            _only(_impl, _name in _symbolic.COUNTS_OUTPUTS
                  | _calculus.COUNTS_OUTPUTS))
del _name, _impl, _numeric, _made


from . import lib_sparse as _lib_sparse  # noqa: E402
from . import lib_ui as _lib_ui  # noqa: E402

_lib_sparse.install()
_lib_ui.install()

# Datetimes, durations and tables answer the older builtins themselves.
install_dispatch(_Library)

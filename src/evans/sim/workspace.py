"""
Block parameters that name workspace variables.
===============================================
In Simulink a Gain of ``Kp`` or a sine at ``2*pi*f`` is evaluated in the
MATLAB workspace each time the model is compiled, which is what makes model
variables and parameter sweeps work: change ``Kp`` at the prompt, run again.

A block keeps such a parameter as text (see
:attr:`~evans.sim.block.Block.expressions`). :func:`resolve_model` evaluates
every one, inside subsystems too, and returns a copy of the model that holds
only numbers, ready for the compiler. The evaluator is whatever the caller
has: the console's workspace in the app, the caller's workspace for ``sim``
typed at the prompt, and an empty MATLAB workspace otherwise
(:func:`default_evaluator`), where ``2*pi`` still works and ``Kp`` does not.

Evaluation happens before a run, on the thread that owns the workspace. The
solver thread only ever sees the resolved copy.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any

import numpy as np

from .block import BlockError, ParamSpec

#: Evaluates one MATLAB expression; raises on an error.
Evaluator = Callable[[str], Any]


#: Constants and functions of numbers an expression may use and still be
#: plain arithmetic: none of them can reach a file, a program or a variable.
_PLAIN_NAMES = frozenset({
    "pi", "e", "E", "inf", "Inf", "nan", "NaN", "eps", "true", "false",
    "eye", "zeros", "ones", "diag", "linspace", "logspace", "sqrt", "exp",
    "log", "log10", "log2", "abs", "sign", "sin", "cos", "tan", "asin",
    "acos", "atan", "atan2", "sinh", "cosh", "tanh", "deg2rad", "rad2deg",
    "round", "floor", "ceil", "fix", "mod", "rem", "min", "max", "sum",
    "prod"})
_NAME = re.compile(r"[A-Za-z_]\w*")
# ASCII: Python reads the full-width letters of a name as the plain ones, so
# they would spell a name this list never sees.
_PLAIN_TEXT = re.compile(r"^[\w\s+\-*/\\^.,;:()\[\]]*$", re.ASCII)


def is_plain(text) -> bool:
    """
    Whether an expression is arithmetic on numbers and nothing else, so that
    evaluating it cannot run anyone's code. No quotes, handles or commands,
    and every name is on the short list above.
    """
    text = str(text)
    if not _PLAIN_TEXT.match(text) or re.search(r"\.\s*[A-Za-z_]", text):
        return False
    # An exponent's e and an imaginary i belong to their number.
    bare = re.sub(r"(?<!\w)(?:\d+\.?\d*|\.\d+)(?:[eEdD][-+]?\d+)?(?:[ij]\b)?",
                  " ", text)
    return all(name in _PLAIN_NAMES for name in _NAME.findall(bare))


_REAL = r"(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?"
_COMPLEX = rf"[-+]?{_REAL}(?:[ij]|[-+]{_REAL}[ij])?"
#: Two or more numbers typed out, some of them complex: ``-1+2i -1-2i``.
_COMPLEX_LIST = re.compile(rf"^{_COMPLEX}(?:[\s,;]+{_COMPLEX})+$")


def evaluate_field(text: str, evaluate: Evaluator) -> Any:
    """
    The value of the text in a block's field.

    The brackets around a list may be left out, as with plain numbers:
    ``-1+2i, -1-2i`` and ``a, 2*a`` are lists too.
    """
    if _COMPLEX_LIST.match(text.strip()):
        return evaluate(f"[{text}]")
    try:
        return evaluate(text)
    except Exception:
        if not re.search(r"[,;]", text):
            raise
    # As a list; if that fails too, its message names the reason better.
    return evaluate(f"[{text}]")


class WorkspaceError(Exception):
    """An expression could not be evaluated, or gave an unusable value."""


_DEFAULT: Evaluator | None = None


def default_evaluator() -> Evaluator:
    """
    An empty MATLAB workspace: constants and the library's functions, no
    variables, and no ``name.m`` from any folder.
    """
    global _DEFAULT
    if _DEFAULT is None:
        from ..console.interpreter import Interpreter
        interpreter = Interpreter()
        interpreter._matlab_runtime().builtin_only = True
        _DEFAULT = interpreter.evaluate
    return _DEFAULT


def plain_evaluate(text: str) -> Any:
    """
    The evaluator for a model that is not trusted: arithmetic on numbers
    (:func:`is_plain`), with the built-in functions whatever files or
    variables share their names. Anything else is refused.
    """
    if not is_plain(text):
        raise WorkspaceError("it is MATLAB code, and the model is not trusted")
    return default_evaluator()(text)


def constant_value(text: str) -> Any:
    """``text`` evaluated with no variables; :class:`WorkspaceError` if not."""
    try:
        return default_evaluator()(text)
    except Exception as exc:                               # noqa: BLE001
        raise WorkspaceError(str(exc)) from exc


def stop_time(value, evaluate: Evaluator | None = None) -> float:
    """A model's StopTime, a number or an expression, as seconds."""
    if isinstance(value, str):
        try:
            value = (evaluate or default_evaluator())(value)
        except Exception as exc:                           # noqa: BLE001
            raise WorkspaceError(
                f"cannot evaluate StopTime = {value}: {_message(exc)}"
            ) from exc
    try:
        arr = np.asarray(value)
        if np.iscomplexobj(arr) and np.any(arr.imag):
            raise ValueError
        arr = np.asarray(arr.real, dtype=float).reshape(-1)
    except (TypeError, ValueError):
        raise WorkspaceError("StopTime must be a number") from None
    if arr.size != 1:                  # the solver checks its sign
        raise WorkspaceError("StopTime must be one number")
    return float(arr[0])


def coerce(spec: ParamSpec, value: Any) -> Any:
    """
    An evaluated value in the form the block expects for this kind.

    ``float`` gives a number (or a flat array, for a vector Gain or
    Constant), ``vector`` a flat array, ``matrix`` a 2-D one; ``data`` is
    passed through for the block to read.
    """
    if spec.kind == "data":
        return value
    try:
        arr = np.asarray(value)
        if arr.dtype.kind == "c":
            if np.any(arr.imag):
                if not spec.complex:
                    raise BlockError(
                        "is complex, and the block takes real values")
                return arr.reshape(-1)
            arr = arr.real
        arr = np.asarray(arr, dtype=float)
    except (TypeError, ValueError):
        raise BlockError(
            f"must be numeric, and it evaluated to "
            f"{type(value).__name__}") from None
    if spec.kind == "matrix":
        if arr.size == 0:
            raise BlockError("is empty")
        return np.atleast_2d(arr)
    if spec.kind == "vector":
        return arr.reshape(-1)
    if arr.size == 0:
        raise BlockError("is empty")
    return float(arr.reshape(-1)[0]) if arr.size == 1 else arr.reshape(-1)


def workspace_variables(evaluate: Evaluator) -> dict[str, Any]:
    """
    The variables behind an evaluator, for the blocks that run MATLAB code.

    An evaluator from the console is a bound method of the interpreter or
    its runtime, whose namespace is the workspace; anything else has none.
    """
    owner = getattr(evaluate, "__self__", None)
    namespace = getattr(owner, "namespace", None)
    if namespace is None:
        namespace = getattr(owner, "ns", None)
    if not isinstance(namespace, dict):
        return {}
    # The console's own Python commands are in there too. Where MATLAB's
    # library has the function, a block uses that one, as a script does: the
    # Python ``step`` draws even in ``[y, t] = step(G)``.
    stock = getattr(owner, "base", None) or getattr(owner, "_presets", None)
    if not stock:
        return dict(namespace)
    runtime = owner if hasattr(owner, "lib") else owner._matlab_runtime()
    return {name: value for name, value in namespace.items()
            if not (name in runtime.lib.names
                    and value is stock.get(name, namespace))}


def bind_code(flat_model, evaluate: Evaluator | None = None) -> None:
    """
    Give the MATLAB code blocks of a flattened model their workspace.

    After flattening, because flattening rebuilds every block from its
    parameters, and what a block read from the workspace is not one.
    """
    from .compile import CompileError

    code = [b for b in flat_model if b.binds_workspace]
    if not code:
        return
    variables = workspace_variables(evaluate or default_evaluator())
    for block in code:
        try:
            block.bind(variables)
        except (BlockError, ValueError, TypeError) as exc:
            raise CompileError(
                f"{block.type_name} {block.block_id!r}: {exc}",
                block.block_id) from exc


def has_code(model) -> bool:
    """
    Whether compiling ``model`` would run text it carries: a parameter that
    is more than arithmetic on numbers, or a block of MATLAB code, at any
    depth. Such a model from someone else is code from someone else, so the
    app asks before it compiles one. Anything unreadable counts as code.
    """
    stop = getattr(model, "settings", {}).get("StopTime")
    if isinstance(stop, str) and not is_plain(stop):
        return True
    for block in model:
        if any(not is_plain(text) for text in block.expressions.values()):
            return True
        if block.binds_workspace or any(
                spec.kind == "code" for spec in block.params_spec):
            return True
        if block.type_name == "Subsystem":
            try:
                if has_code(block.inner_model()):
                    return True
            except Exception:                              # noqa: BLE001
                return True
    return False


def has_expressions(model) -> bool:
    """Whether any block, at any depth, has a parameter left to evaluate."""
    for block in model:
        if block.expressions:
            return True
        if block.type_name == "Subsystem" and _dict_has_expressions(
                block.params.get("model")):
            return True
    return False


def _dict_has_expressions(data) -> bool:
    if not data:
        return False
    from .block import create
    for entry in data.get("blocks", []):
        if entry.get("type") == "Subsystem":
            if _dict_has_expressions(entry.get("params", {}).get("model")):
                return True
            continue
        try:
            block = create(entry["type"], "__probe__",
                           **{k: v for k, v in entry.get("params", {}).items()
                              if k != "model"})
        except (BlockError, KeyError, ValueError, TypeError):
            continue
        if block.expressions:
            return True
    return False


def resolve_model(model, evaluate: Evaluator | None = None, _path: str = ""):
    """
    A copy of ``model`` with every workspace expression evaluated.

    Raises :class:`~evans.sim.compile.CompileError` naming the block, the
    parameter and the text when an expression fails or gives a value the
    block cannot use, so the message reads like Simulink's: which block,
    which box, what was typed.
    """
    from .compile import CompileError

    evaluate = evaluate or default_evaluator()
    resolved = model.copy()
    for block in resolved:
        where = f"{_path}{block.block_id}"
        if block.type_name == "Subsystem":
            inner = block.inner_model()
            if has_expressions(inner):
                block.set_param("model", resolve_model(
                    inner, evaluate, f"{where}/").to_dict())
            continue
        if not block.expressions:
            continue
        values: dict[str, Any] = {}
        for name, text in block.expressions.items():
            spec = block.spec(name)
            try:
                raw = (evaluate(text) if spec.kind == "data"
                       else evaluate_field(text, evaluate))
            except Exception as exc:                       # noqa: BLE001
                raise CompileError(
                    f"{block.type_name} {where!r}: cannot evaluate "
                    f"{spec.label} = {text}: {_message(exc)}", where) from exc
            try:
                values[name] = coerce(spec, raw)
            except BlockError as exc:
                raise CompileError(
                    f"{block.type_name} {where!r}: {spec.label} = {text} "
                    f"{exc}", where) from exc
        try:
            block.resolve(values)
        except (BlockError, ValueError, TypeError) as exc:
            shown = ", ".join(f"{block.spec(n).label} = {t}"
                              for n, t in block.expressions.items()) \
                or ", ".join(f"{block.spec(n).label} = {v}"
                             for n, v in values.items())
            raise CompileError(
                f"{block.type_name} {where!r} ({shown}): {exc}", where) from exc
    return resolved


def _message(exc: BaseException) -> str:
    text = str(exc).strip()
    for prefix in ("Error: ", "MatlabError: "):
        if text.startswith(prefix):
            text = text[len(prefix):]
    return text or type(exc).__name__

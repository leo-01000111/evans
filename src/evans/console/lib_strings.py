"""
More text, and checking inputs.
===============================
The string functions MATLAB added with string arrays (``replace``,
``extractAfter``, ``compose``), text read back as numbers (``sscanf``),
missing values (``ismissing``, ``fillmissing``), and what a function uses to
check how it was called (``narginchk``, ``validatestring``).

A mixin of :class:`.matlab_runtime._Library`, beside :mod:`.lib_text`: text
in as char comes out as char, a string (array) as a string (array); the
runtime turns the answer back for the names in ``_STRING_KEEP``.
"""

from __future__ import annotations

import contextlib
import io
import re
import time

import numpy as np

from .lib_lang import _caller_frame
from .lib_stats import _axis_of, _out
from .lib_text import _logical_shaped, _map, _pattern_list, _texts
from .matlab_runtime import (
    COLON,
    Cell,
    MatlabError,
    Missing,
    Str,
    StrArray,
    _as2d,
    _as_text,
    _is_number,
    _nargout,
    _normalise,
    _scalar_of,
    _strarray,
)


def _where(text: str, mark, who: str, after: bool) -> int | None:
    """
    Where a mark (some text, or a position) ends or begins in ``text``,
    counted from 0; None when it is not there.
    """
    if isinstance(mark, str):
        i = text.find(mark)
        return None if i < 0 else i + len(mark) * after
    at = int(_scalar_of(mark))
    if not 1 <= at <= len(text):
        raise MatlabError(f"{who}: the position must be between 1 and the "
                          f"number of characters.")
    return at if after else at - 1


class StringLibrary:
    """See the module's docstring."""

    # ── replacing ───────────────────────────────────────────────

    def f_replace(self, s, old, new):
        """``replace(s, old, new)``: each of ``old`` by its ``new``."""
        olds = _pattern_list(old, "replace")
        news = _pattern_list(new, "replace")
        if len(news) == 1:
            news = news * len(olds)
        if len(news) != len(olds):
            raise MatlabError("The number of old and new texts must match.")
        table = dict(zip(olds, news, strict=True))
        # At each place the first listed of the longest matches wins.
        finder = re.compile("|".join(re.escape(o) for o in sorted(
            (o for o in olds if o), key=len, reverse=True)) or r"(?!)")
        return _map(s, lambda t: finder.sub(lambda m: table[m.group(0)], t),
                    "replace")

    def f_erase(self, s, pattern):
        return self.f_replace(s, pattern, "")

    # ── taking parts ────────────────────────────────────────────

    def _part(self, s, mark, who: str, after: bool):
        def part(t: str):
            i = _where(t, mark, who, after)
            if i is None:
                return Missing("") if isinstance(s, (Str, StrArray)) else ""
            return t[i:] if after else t[:i]
        if isinstance(s, StrArray):
            return _strarray([part(t) for t in s], s.rows)
        if isinstance(s, Str):
            out = part(s)
            return out if isinstance(out, Missing) else Str(out)
        return _map(s, part, who)

    def f_extractAfter(self, s, mark):
        return self._part(s, mark, "extractAfter", True)

    def f_extractBefore(self, s, mark):
        return self._part(s, mark, "extractBefore", False)

    def _between(self, s, first, last, options, who: str, change):
        """The stretches of ``s`` between two marks, handed to ``change``."""
        inclusive = not isinstance(first, str)
        for k in range(0, len(options) - 1, 2):
            if _as_text(options[k]).lower() == "boundaries":
                inclusive = _as_text(options[k + 1]).lower() == "inclusive"

        def spans(t: str) -> list[tuple[int, int]]:
            if not isinstance(first, str):
                a, b = int(_scalar_of(first)), int(_scalar_of(last))
                if not (1 <= a <= len(t) + 1 and a - 1 <= b <= len(t)):
                    raise MatlabError(f"{who}: the positions are outside "
                                      f"the text.")
                return [(a - 1, b) if inclusive else (a, b - 1)]
            found, at = [], 0
            while (i := t.find(first, at)) >= 0:
                j = t.find(last, i + len(first))
                if j < 0:
                    break
                found.append((i, j + len(last)) if inclusive
                             else (i + len(first), j))
                at = j + len(last)
            return found
        return change(spans)

    def f_extractBetween(self, s, first, last, *options):
        def take(spans):
            texts = _texts(s, "extractBetween")
            rows = [[t[a:b] for a, b in spans(t)] for t in texts]
            if len({len(r) for r in rows}) > 1:
                raise MatlabError("extractBetween: each text must have the "
                                  "same number of matches.")
            if isinstance(s, (Str, StrArray)):
                if not rows[0]:
                    return StrArray([])
                flat = [r[k] for k in range(len(rows[0])) for r in rows]
                return _strarray(rows[0], len(rows[0])) if len(
                    rows) == 1 else _strarray(flat, len(rows))
            if len(rows) == 1:
                return Cell(rows[0], rows=len(rows[0]))
            return Cell([r[k] for k in range(len(rows[0])) for r in rows],
                        rows=len(rows))
        return self._between(s, first, last, options, "extractBetween", take)

    def f_replaceBetween(self, s, first, last, new, *options):
        def swap(spans):
            def one(t: str) -> str:
                for a, b in reversed(spans(t)):
                    t = t[:a] + _as_text(new) + t[b:]
                return t
            return _map(s, one, "replaceBetween")
        return self._between(s, first, last, options, "replaceBetween", swap)

    def f_eraseBetween(self, s, first, last, *options):
        return self.f_replaceBetween(s, first, last, "", *options)

    def f_insertAfter(self, s, mark, new):
        return self._insert(s, mark, new, "insertAfter", True)

    def f_insertBefore(self, s, mark, new):
        return self._insert(s, mark, new, "insertBefore", False)

    def _insert(self, s, mark, new, who: str, after: bool):
        new = _as_text(new)

        def one(t: str) -> str:
            if isinstance(mark, str):
                return t.replace(mark, mark + new if after else new + mark) \
                    if mark else t
            at = int(_scalar_of(mark)) - (not after)
            if not 0 <= at <= len(t):
                raise MatlabError(f"{who}: the position is outside the "
                                  f"text.")
            return t[:at] + new + t[at:]
        return _map(s, one, who)

    def f_strip(self, s, *args):
        """``strip(s)``, ``strip(s, 'left')``, ``strip(s, 'both', c)``."""
        side, chars = "both", None
        for a in args:
            word = _as_text(a)
            if word.lower() in ("left", "right", "both"):
                side = word.lower()
            elif len(word) == 1:
                chars = word
            else:
                raise MatlabError("strip: the character to strip is one "
                                  "character.")
        cut = {"both": str.strip, "left": str.lstrip,
               "right": str.rstrip}[side]
        return _map(s, lambda t: cut(t, chars), "strip")

    def f_reverse(self, s):
        return _map(s, lambda t: t[::-1], "reverse")

    # ── asking ──────────────────────────────────────────────────

    def f_count(self, s, pattern, *args):
        """How often ``pattern`` (any of them) occurs in each text."""
        texts = _texts(s, "count")
        patterns = [p for p in _pattern_list(pattern, "count") if p]
        fold = len(args) == 2 and bool(_scalar_of(args[1]))

        def number(t: str) -> float:
            if fold:
                return float(sum(t.lower().count(p.lower())
                                 for p in patterns))
            return float(sum(t.count(p) for p in patterns))
        found = [number(t) for t in texts]
        if isinstance(s, str):
            return found[0]
        return _normalise(np.array(found).reshape(s.dims, order="F"))

    def f_matches(self, s, pattern, *args):
        texts = _texts(s, "matches")
        patterns = _pattern_list(pattern, "matches")
        if len(args) == 2 and bool(_scalar_of(args[1])):
            texts = [t.lower() for t in texts]
            patterns = [p.lower() for p in patterns]
        return _logical_shaped(s, [t in patterns for t in texts])

    # ── to and from numbers ─────────────────────────────────────

    def f_compose(self, fmt, *args):
        """
        ``compose("%d of %d", A)``: one text per row of ``A``, a column per
        format that the row fills.
        """
        formats = [str(f) for f in fmt] if isinstance(fmt, Cell) \
            else [str(fmt)]
        columns: list[list] = []
        for a in args:
            if isinstance(a, Cell):
                grid = a.grid()
                columns += [[row[j] for row in grid]
                            for j in range(len(grid[0]) if grid else 0)]
            elif isinstance(a, str):
                columns.append([a])
            else:
                M = _as2d(np.asarray(a))
                columns += [[v.item() for v in M[:, j]]
                            for j in range(M.shape[1])]
        rows = max((len(c) for c in columns), default=1)
        if any(len(c) not in (1, rows) for c in columns):
            raise MatlabError("compose: the inputs must have the same "
                              "number of rows.")
        table = [[c[i if len(c) > 1 else 0] for c in columns]
                 for i in range(rows)]
        out: list[list[str]] = []
        per_format = len(formats) == rows and len(formats) > 1
        for i, values in enumerate(table):
            f = formats[i] if per_format else formats[0]
            takes = len(re.findall(r"%(?!%)", f))
            if not values:
                out.append([self.f_sprintf(f)])
                continue
            step = takes or len(values)
            out.append([self.f_sprintf(f, *values[k:k + step])
                        for k in range(0, len(values), step)])
        flat = [out[i][j] for j in range(len(out[0]))
                for i in range(len(out))]
        if isinstance(fmt, (Str, StrArray)):
            return _strarray(flat, len(out))
        return Cell(flat, rows=len(out))

    @_nargout
    def f_sscanf(self, text, fmt, sizeA=None, nargout=1):
        """``A = sscanf(txt, '%d,')``: numbers read out of text."""
        from .lib_files import _fscanf, _limit, _shape_output
        if not isinstance(text, str):
            raise MatlabError("First argument must be a text scalar.")
        values, chars_only, count, used = _fscanf(str(text), _as_text(fmt),
                                                  _limit(sizeA))
        if chars_only:
            out = "".join(chr(int(v)) for v in values)
        else:
            out = _shape_output(values, sizeA) if values \
                else np.zeros((0, 0))
        return out if nargout <= 1 else (out, float(count), "",
                                         float(used + 1))[:nargout]

    # ── missing values ──────────────────────────────────────────

    def f_missing(self):
        """The missing string, ``<missing>``."""
        return Missing("")

    def f_ismissing(self, x):
        if isinstance(x, (StrArray, Str)):
            items = list(x) if isinstance(x, StrArray) else [x]
            return _logical_shaped(x, [isinstance(v, Missing)
                                       for v in items])
        if isinstance(x, Cell):
            return _logical_shaped(x, [v == "" for v in x])
        if isinstance(x, str):
            return _normalise(np.array([[c == " " for c in x]]))
        if hasattr(x, "columns"):                             # a table
            return _normalise(np.column_stack([np.asarray(
                self.f_ismissing(self.rt.field(x, c)), bool).reshape(-1)
                for c in x.columns]))
        return self.rt.call(self.f_isnan, (x,), nargout=1) \
            if type(x).__module__.startswith("numpy") \
            or _is_number(x) else self.f_isnat(x)

    @_nargout
    def f_rmmissing(self, x, dim=None, nargout=1):
        """Without the elements (rows of a matrix) that hold a missing
        value."""
        gone = np.atleast_2d(np.asarray(self.f_ismissing(x), bool))
        if hasattr(x, "columns"):
            bad = gone.reshape(x.height, -1).any(axis=1)
            keep = np.flatnonzero(~bad) + 1.0
            out = self.rt.index(x, (keep.reshape(-1, 1), COLON))
        elif 1 in gone.shape:
            bad = gone.reshape(-1)
            out = self.rt.index(x, (np.flatnonzero(~bad) + 1.0,))
        else:
            axis = _axis_of(np.asarray(x), dim)
            bad = gone.any(axis=1 - axis)
            keep = np.flatnonzero(~bad) + 1.0
            out = self.rt.index(x, (keep, COLON) if axis == 0
                                else (COLON, keep))
        return out if nargout <= 1 else (out, _normalise(bad))

    def f_fillmissing(self, x, method, *rest):
        """``fillmissing(A, 'constant', v)``, ``'previous'``, ``'next'``,
        ``'nearest'`` or ``'linear'``."""
        word = _as_text(method).lower()
        rest = list(rest)
        value = float(_scalar_of(rest.pop(0))) if word == "constant" and rest \
            else None
        if word not in ("constant", "previous", "next", "nearest",
                        "linear") or (word == "constant" and value is None):
            raise MatlabError(f"fillmissing: Evans does not support the "
                              f"method '{method}'.")
        A = _as2d(np.asarray(x, float))
        axis = _axis_of(x, rest[0] if rest else None)
        V = A if axis == 0 else A.T
        M = V.copy()
        for j in range(M.shape[1]):
            c = M[:, j]
            bad = np.isnan(c)
            good = np.flatnonzero(~bad)
            if word == "constant":
                c[bad] = value
                continue
            for i in np.flatnonzero(bad):
                k = np.searchsorted(good, i)
                before = good[k - 1] if k else None
                after = good[k] if k < good.size else None
                if word == "previous":
                    pick = before
                elif word == "next":
                    pick = after
                elif word == "nearest":
                    pick = after if before is None or (
                        after is not None and after - i <= i - before) \
                        else before
                else:
                    if good.size < 2:
                        continue
                    # Between its neighbours, or along the line of the
                    # nearest two beyond the ends.
                    j0 = min(max(k - 1, 0), good.size - 2)
                    a, b = good[j0], good[j0 + 1]
                    va, vb = V[a, j], V[b, j]
                    c[i] = va + (vb - va) * (i - a) / (b - a)
                    continue
                if pick is not None:
                    c[i] = V[pick, j]
        return _out(M if axis == 0 else M.T)

    # ── files of lines ──────────────────────────────────────────

    def f_readlines(self, filename, *_):
        """A string array, a line of the file each."""
        from .mfile import decode_m
        try:
            with open(self.rt.locate(filename), "rb") as handle:
                lines = decode_m(handle.read()).split("\n")
        except OSError:
            raise MatlabError(f"Unable to find or open "
                              f"'{_as_text(filename)}'.") from None
        return _strarray(lines, len(lines))

    def f_writelines(self, lines, filename, *_):
        with open(self.rt.resolve(filename), "w", encoding="utf-8",
                  newline="\n") as handle:
            handle.write("".join(t + "\n" for t in _texts(lines,
                                                          "writelines")))

    # ── how a function was called ───────────────────────────────

    @staticmethod
    def _count_in_caller(name: str) -> int:
        frame = _caller_frame()
        if frame is None or name not in frame.f_locals:
            raise MatlabError(f"You can only call {name}chk from within a "
                              f"MATLAB function.")
        return int(frame.f_locals[name])

    def f_narginchk(self, low, high):
        n = self._count_in_caller("nargin")
        if n < _scalar_of(low):
            raise MatlabError("Not enough input arguments.",
                              "MATLAB:narginchk:notEnoughInputs")
        if n > _scalar_of(high):
            raise MatlabError("Too many input arguments.",
                              "MATLAB:narginchk:tooManyInputs")

    def f_nargoutchk(self, low, high):
        n = self._count_in_caller("nargout")
        if n < _scalar_of(low):
            raise MatlabError("Not enough output arguments.",
                              "MATLAB:nargoutchk:notEnoughOutputs")
        if n > _scalar_of(high):
            raise MatlabError("Too many output arguments.",
                              "MATLAB:nargoutchk:tooManyOutputs")

    def f_validatestring(self, text, choices, *_):
        """The one of ``choices`` that ``text`` begins, whatever its case."""
        words = list(_texts(choices, "validatestring"))
        low = _as_text(text).lower()
        hits = [w for w in words if w.lower().startswith(low)]
        exact = [w for w in hits if w.lower() == low]
        if exact:
            return exact[0]
        # One that begins all the others is the answer.
        short = min(hits, key=len, default=None)
        if short is not None and all(w.lower().startswith(short.lower())
                                     for w in hits):
            return short
        listed = ", ".join(f"'{w}'" for w in words)
        raise MatlabError(
            f"Expected input to match one of these values:\n\n{listed}\n\n"
            f"The input, '{_as_text(text)}', "
            + ("matched more than one valid value." if hits else
               "did not match any of the valid values."),
            "MATLAB:unrecognizedStringChoice" if not hits else
            "MATLAB:ambiguousStringChoice")

    def f_isvarname(self, text):
        from .matlab import _KEYWORDS
        return isinstance(text, str) and bool(re.fullmatch(
            r"[A-Za-z]\w{0,62}", text)) and text not in _KEYWORDS

    def f_evalc(self, text):
        """What running ``text`` would have printed."""
        heard = io.StringIO()
        with contextlib.redirect_stdout(heard):
            self.f_eval(text)
        return heard.getvalue()

    @_nargout
    def f_builtin(self, name, *args, nargout=1):
        fn = getattr(self, "f_" + _as_text(name), None)
        if fn is None:
            raise MatlabError(f"Cannot find builtin function "
                              f"'{_as_text(name)}'.")
        return self.rt.call(fn, args, nargout=nargout)

    def f_nthargout(self, n, *args):
        """``nthargout(2, @max, x)``: the second output alone."""
        args = list(args)
        total = None
        if args and _is_number(args[0]):
            total = int(args.pop(0))
        picks = [int(v) for v in np.asarray(n, float).reshape(-1)]
        fn = self._resolve_function(args.pop(0), "nthargout")
        out = self.rt.call(fn, tuple(args), nargout=total or max(picks))
        out = out if isinstance(out, tuple) else (out,)
        return out[picks[0] - 1] if len(picks) == 1 else Cell(
            [out[k - 1] for k in picks])

    def f_timeit(self, fn, *_):
        """The typical time a function of no inputs takes, in seconds."""
        times = []
        until = time.perf_counter() + 0.5
        while len(times) < 3 or (time.perf_counter() < until
                                 and len(times) < 1000):
            start = time.perf_counter()
            self.rt.call(fn, (), nargout=1)
            times.append(time.perf_counter() - start)
        return float(np.median(times))

    def f_doc(self, name=None, *more):
        from .api import help_cmd
        if more:                              # doc UAV Toolbox
            words = " ".join(_as_text(v) for v in (name, *more))
            print(f"Evans has no documentation page for '{words}'.")
            return None
        return help_cmd(None if name is None else _as_text(name))

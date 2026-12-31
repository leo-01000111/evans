"""
The jumps of code that reads the clock.
=======================================
A Pulse or a Step says in advance when it jumps, and a variable-step solver
stops there. ``10*(u>5)*(u<5.1)`` in a Fcn block, fed by a Clock, is the same
pulse, but the solver knows nothing of it: with nothing else going on it takes
steps of seconds and passes over it, and the run looks fine.

The part of a model that depends on the time alone can be worked out before
the run. :func:`time_edges` samples it finely, finds each jump in it, and each
crossing it causes in a Sign, a Compare or a Saturation further on, and gives
both sides of each to the solver as source edges.
"""

from __future__ import annotations

import ast
import re

import numpy as np

#: Blocks whose output is a function of their inputs and the time, no more.
_MEMORYLESS = frozenset("""
    Constant Step Ramp Sine Chirp Pulse FromWorkspace Clock RepeatingSequence
    SignalBuilder RelationalOperator CompareToConstant CompareToZero
    LogicalOperator BitwiseOperator Gain Sum Product Abs Sign Trig
    MathFunction MinMax Mux Demux Selector Saturation DeadZone Quantizer
    Switch Lookup1D Lookup2D Prelookup PrelookupInterp Fcn MATLABFunction
    """.split())
#: Blocks that can turn the time into something that changes fast.
_SHAPING = frozenset(("Fcn", "MATLABFunction", "Trig", "MathFunction"))

_JUMPS = re.compile(
    r"[<>]|==|~=|&|\||\b(?:if|switch|while|mod|rem|floor|ceil|fix|round|sign|"
    r"heaviside|square|sawtooth|idivide|any|all|isequal|xor)\b")
_REPEATS = re.compile(
    r"\b(?:mod|rem|floor|ceil|fix|round|sin|cos|tan|square|sawtooth)\b")
_RANDOM = re.compile(r"\b(?:rand\w*|\w+rnd|tic|toc|clock|now|cputime)\b")
_NUMBER = re.compile(r"(?<![\w.])(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")
_SAMPLES = 5_000
_MOST_SAMPLES = 40_000
#: More jumps than this are not followed one by one.
_MOST_JUMPS = 5_000


class _CannotLook(Exception):
    """The code failed at one of the times tried."""


def code_of(block) -> str:
    """The MATLAB code of a block, without comments and texts."""
    text = str(block.params.get("expr", block.params.get("code", "")))
    return re.sub(r"%[^\n]*|\"[^\"\n]*\"", " ", text)


def may_jump(block) -> bool:
    """Whether a block's code can jump although its inputs do not."""
    return block.type_name in ("Fcn", "MATLABFunction") \
        and bool(_JUMPS.search(code_of(block)))


def time_edges(compiled, ev, t_end: float, known: np.ndarray,
               run_warnings: list[str], pulse,
               step: float | None = None
               ) -> np.ndarray:
    """
    The instants to stop at, two for each jump: just before and after.

    ``known`` are the times the run will stop at or log anyway. A jump at one
    of them is given as that very time and one a little off it, on the side
    where the value differs: the solver takes times closer than 1e-9 for the
    same, and a sample hit must not come twice. ``pulse`` is called often, and
    may raise to stop the run. ``step`` is the longest step
    the user set.
    """
    watched, scanned, mixed = _watched(compiled)
    if t_end <= 0:
        return np.zeros(0)
    at, ev.step_cap = _in_mixed_code(compiled, mixed, t_end,
                                      run_warnings, step)
    if not watched:
        return at
    x, xd = compiled.initial_state()

    def look(t: float) -> np.ndarray:
        pulse(0.0)
        try:
            return seen_at(t)
        except Exception as exc:                            # noqa: BLE001
            raise _CannotLook from exc

    def seen_at(t: float) -> np.ndarray:
        ev._values = {}
        seen = []
        for bid in scanned:
            outs = ev._output(bid, t, x, xd)
            if bid not in watched:
                continue
            block = compiled.plans[bid].block
            if watched[bid]:                    # its own output jumps
                seen += outs
            else:                               # it switches over
                u = ev._inputs(compiled.plans[bid])
                sides = block.zero_crossings(t, x[:0], xd[:0], u)
                seen.append(np.atleast_1d(np.asarray(sides, float)) >= 0)
        return np.concatenate([np.ravel(v).astype(float) for v in seen])

    points, numbers, short = _grid(compiled, scanned, t_end)
    known = np.unique(np.concatenate([known, numbers, [t_end]]))
    beside = 4e-9 * t_end

    def both_sides(lo, hi, flo, fhi) -> tuple[float, float]:
        near = known[np.abs(known - hi) <= beside]
        if not len(near):
            return lo, hi
        at = float(near[np.argmin(np.abs(near - hi))])
        value = look(at)
        if np.abs(value - flo).max() < np.abs(value - fhi).max():
            return at, at + beside
        return at - beside, at

    try:
        jumps = _jumps(look, points, t_end)
        edges = [t for jump in jumps or () for t in both_sides(*jump)]
    except _CannotLook:
        return at          # the run meets the same error, and says so
    finally:
        ev._values = {}
    names = ", ".join(bid for bid in scanned
                      if compiled.plans[bid].block.type_name in _SHAPING)
    if jumps is None:
        run_warnings.append(
            f"{names} may change too often in {t_end:g} s for every change to "
            f"be seen. Shorten the run, or set a Step well below one change.")
    elif short:
        run_warnings.append(
            f"{names} may give pulses shorter than {points[1]:.2g} s, and "
            f"some could be missed. Shorten the run, or set the Step.")
    return np.concatenate([at, [t for t in edges if 0 < t < t_end]])


def _in_mixed_code(compiled, mixed, t_end: float, run_warnings: list[str],
                   step: float | None) -> tuple[np.ndarray, float]:
    """
    Edges and a longest step for code that reads the clock and the model's
    signals together, as a PWM whose duty is a control signal does. When it
    jumps is not known before the run, but a time written in it, and the
    start of each period of a ``mod``, are.
    """
    at: list[np.ndarray] = [np.zeros(0)]
    cap = np.inf
    for bid in mixed:
        near = np.array(sorted(_numbers(compiled.plans[bid].block)))
        at += [near, near + 4e-9 * t_end]
        cycles, unread = _cycles(compiled, bid)
        if unread and not step:
            run_warnings.append(
                f"The period of {bid} cannot be read from its code, and short "
                f"pulses could be missed. Set the Step well below one pulse, "
                f"or write mod(t, T) with T a number.")
        for start, apart, period in cycles:
            if t_end / period > _MOST_JUMPS:
                run_warnings.append(
                    f"{bid} repeats every {period:.4g} s, and some of its "
                    f"pulses could be missed in {t_end:g} s. Shorten the "
                    f"run, or set the Step.")
                continue
            if step and step > period / 4:
                run_warnings.append(
                    f"{bid} repeats every {period:.4g} s, and with a Step of "
                    f"{step:g} s some of its pulses could be missed.")
            each = start + apart * np.arange(
                np.ceil(-start / apart), np.floor((t_end - start) / apart) + 1)
            # A short pulse may end there or begin there, and rounding puts
            # the time itself on either side.
            at += [each - 4e-9 * t_end, each, each + 4e-9 * t_end]
            cap = min(cap, period / 10)
    edges = np.concatenate(at)
    return edges[(edges > 0) & (edges < t_end)], cap


#: Where each function has its jumps or peaks, or is half way: at ``first + k*apart`` of its
#: argument, and its period. ``mod`` has those of its second argument.
_CYCLIC = {
    "mod": None, "rem": None,
    "floor": (0.0, 0.5, 1.0), "ceil": (0.0, 0.5, 1.0), "fix": (0.0, 0.5, 1.0),
    "round": (0.0, 0.5, 1.0),
    "sin": (np.pi / 2, np.pi, 2 * np.pi), "cos": (0.0, np.pi, 2 * np.pi),
    "tan": (np.pi / 2, np.pi, np.pi), "square": (0.0, np.pi, 2 * np.pi),
    "sawtooth": (0.0, np.pi, 2 * np.pi),
}


def _cycles(compiled, bid: str) -> tuple[list[tuple[float, ...]], bool]:
    """
    ``(start, apart, period)`` in seconds for each function in a block's code
    that repeats with the time, and whether there is one that was not read.
    """
    block = compiled.plans[bid].block
    text = re.sub(r"\bu\s*\(\s*(\d+)\s*\)", r"u__\1", code_of(block))
    # Each name as a + b*t; None for one that follows the time in another way.
    known: dict[str, tuple[float, float] | None] = {
        "pi": (np.pi, 0.0),
        **{k: (v, 0.0) for k, v in _workspace(block).items()}}
    signals = _signals(compiled, bid)
    known = {k: v for k, v in known.items() if k not in signals}
    known.update({k: v for k, v in signals.items() if v != "signal"})
    given = re.findall(r"(?<![\w.])([A-Za-z]\w*)\s*=(?!=)\s*([^;,\n]*)", text)
    names = [name for name, _ in given]
    for name, value in given:
        line = _line(value, known)
        if names.count(name) > 1:       # one value here and another there
            line = "signal" if line == "signal" and known.get(name, 0) \
                is not None else None
        known.pop(name, None)
        if line != "signal":
            known[name] = line
    found, unread = [], False
    for call in re.finditer(rf"\b({'|'.join(_CYCLIC)})\s*\(", text):
        inside = _arguments(text, call.end())
        line = _line(inside[0], known) if inside else None
        if line == "signal" or line is not None and not line[1]:
            continue                    # it does not follow the time
        shape = _CYCLIC[call.group(1)]
        if shape is None:
            every = _line(inside[1], known) if len(inside) == 2 else None
            shape = (0.0, abs(every[0]) / 2, abs(every[0])) \
                if isinstance(every, tuple) and every[0] and not every[1] \
                else None
        if line is None or shape is None:
            unread = True
            continue
        a, b = line
        first, apart, period = shape
        found.append(((first - a) / b, apart / abs(b), period / abs(b)))
    return found, unread


def _signals(compiled, bid: str) -> dict:
    """
    What each input of a block is in its code: ``(0, 1)`` for the time, None
    for something made of the time, ``"signal"`` for the rest.
    """
    def kind(conn, element: int = 0):
        if conn is None:
            return "signal"
        plan = compiled.plans[conn.src.block]
        if plan.block.type_name == "Clock":
            return 0.0, 1.0
        if plan.block.type_name == "Mux":
            for source, width in zip(plan.input_conns, plan.input_widths,
                                     strict=True):
                if element < width:
                    return kind(source, element)
                element -= width
        # A delay or a filter may stand in between: it follows the time too.
        seen, front = {conn.src.block}, [conn.src.block]
        while front:
            for c in compiled.plans[front.pop()].input_conns:
                if c is None or c.src.block in seen:
                    continue
                if compiled.plans[c.src.block].block.type_name == "Clock":
                    return None if plan.block.type_name in _MEMORYLESS \
                        else "signal"
                seen.add(c.src.block)
                front.append(c.src.block)
        return "signal"

    plan = compiled.plans[bid]
    if plan.block.type_name == "Fcn":
        conn, width = plan.input_conns[0], plan.input_widths[0]
        each = {f"u__{k + 1}": kind(conn, k) for k in range(width)}
        return {**each, "u": each["u__1"] if width == 1 else None}
    return {port: kind(conn) for port, conn in
            zip(plan.block.inputs, plan.input_conns, strict=True)}


def _arguments(text: str, at: int) -> list[str]:
    """The arguments of the call whose bracket opened just before ``at``."""
    depth, parts = 1, [""]
    for c in text[at:]:
        depth += (c in "([{") - (c in ")]}")
        if not depth:
            return parts
        if c == "," and depth == 1:
            parts.append("")
        else:
            parts[-1] += c
    return []


def _line(text: str, known: dict):
    """
    An expression as ``(a, b)`` for ``a + b*t``; ``"signal"`` when it has
    nothing to do with the time, None when it has, in another way.
    """
    try:
        tree = ast.parse(re.sub(r"\.(?=[*/^])", "", text).replace("^", "**")
                         .strip(), mode="eval").body
        return _of_time(tree, known)
    except (SyntaxError, ValueError, ArithmeticError, TypeError):
        pass
    words = set(re.findall(r"[A-Za-z]\w*", text))
    follows = any(w in known and (known[w] is None or known[w][1])
                  for w in words)
    return None if follows else "signal"


def _of_time(node, known: dict) -> tuple[float, float]:
    """``(a, b)`` of a parsed expression; ValueError when it is not one."""
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return float(node.value), 0.0
    if isinstance(node, ast.Name) and known.get(node.id) is not None:
        return known[node.id]
    if isinstance(node, ast.UnaryOp):
        a, b = _of_time(node.operand, known)
        if isinstance(node.op, ast.USub):
            return -a, -b
        if isinstance(node.op, ast.UAdd):
            return a, b
    if isinstance(node, ast.BinOp):
        (a, b), (c, d) = (_of_time(n, known) for n in (node.left, node.right))
        if isinstance(node.op, ast.Add):
            return a + c, b + d
        if isinstance(node.op, ast.Sub):
            return a - c, b - d
        if isinstance(node.op, ast.Mult) and not (b and d):
            return a * c, a * d + b * c
        if isinstance(node.op, ast.Div) and not d:
            return a / c, b / c
        if isinstance(node.op, ast.Pow) and not (b or d) and abs(d) < 100:
            return float(a ** c), 0.0
    raise ValueError


def _workspace(block) -> dict[str, float]:
    """The numbers a block's code takes from the workspace."""
    code = getattr(block, "_code", None)
    values = {name: (code._glob or {}).get(name)
              for name in getattr(code, "free", ())}
    return {k: abs(float(v)) for k, v in values.items()
            if isinstance(v, (int, float, np.integer, np.floating))}


def _numbers(block) -> set[float]:
    """The numbers a block's code holds, above 0."""
    found = {float(n) for n in _NUMBER.findall(code_of(block))}
    found |= set(_workspace(block).values())
    return {n for n in found if n > 0 and np.isfinite(n)}


def _watched(compiled) -> tuple[dict[str, bool], list[str], list[str]]:
    """
    The blocks to watch, True for one whose own output jumps, all the blocks
    to evaluate for them, in order, and the blocks with code that reads a
    signal of the model besides the time.
    """
    looped = {bid for loop in compiled.loops for bid in loop.members}
    pure: list[str] = []            # functions of the time alone
    shaped: set[str] = set()        # … with a shaping block before them
    watched: dict[str, bool] = {}
    for bid in compiled.order:
        plan = compiled.plans[bid]
        block = plan.block
        feeds = [c.src.block for c in plan.input_conns if c is not None]
        if block.type_name not in _MEMORYLESS or bid in looped \
                or block.n_states or block.n_dstates or plan.sample_time > 0 \
                or any(f not in pure for f in feeds):
            continue
        code = block.type_name in ("Fcn", "MATLABFunction")
        if code and _RANDOM.search(code_of(block)):
            continue
        pure.append(bid)
        if not feeds:
            continue
        if block.type_name in _SHAPING or shaped.intersection(feeds):
            shaped.add(bid)
        if bid not in shaped:
            continue
        if may_jump(block) or block.type_name == "MathFunction" \
                and str(block.params.get("function", "")) in ("mod", "rem") \
                or block.type_name == "Quantizer":
            watched[bid] = True
        elif not code and block.n_zero_crossings(list(plan.input_widths)) != 0:
            watched[bid] = False
    # A Constant alone does not change, so neither does what it feeds.
    moving: set[str] = set()
    needed: set[str] = set(watched)
    for bid in pure:
        plan = compiled.plans[bid]
        feeds = [c.src.block for c in plan.input_conns if c is not None]
        if moving.intersection(feeds) or not feeds \
                and plan.block.type_name != "Constant":
            moving.add(bid)
    watched = {bid: own for bid, own in watched.items() if bid in moving}
    needed = set(watched)
    for bid in reversed(pure):
        if bid in needed:
            needed |= {c.src.block for c in compiled.plans[bid].input_conns
                       if c is not None}
    mixed = [bid for bid, plan in compiled.plans.items()
             if bid not in pure and may_jump(plan.block)
             and any(c is not None and c.src.block in moving
                     for c in plan.input_conns)]
    return watched, [bid for bid in pure if bid in needed], mixed


def _grid(compiled, scanned, t_end: float
          ) -> tuple[np.ndarray, np.ndarray, bool]:
    """
    Where to look first: evenly over the run, and on both sides of every
    number in the code, so that a single pulse is seen however short. Also
    those numbers. The flag says that repeated pulses may be too short for it.
    """
    numbers: set[float] = set()
    least = np.inf
    for bid in scanned:
        block = compiled.plans[bid].block
        if block.type_name not in ("Fcn", "MATLABFunction"):
            continue
        text, here = code_of(block), _numbers(block)
        numbers |= here
        if _REPEATS.search(text) and _JUMPS.search(text):
            least = min([least, *here])
    wanted = max(_SAMPLES, 3 * t_end / least)
    n = int(min(wanted, _MOST_SAMPLES))
    at = np.array([v for v in numbers if v < t_end])
    near = 1e-9 * t_end
    grid = np.concatenate([np.linspace(0.0, t_end, n + 1), at - near, at,
                           at + near])
    return np.unique(grid[(grid >= 0) & (grid <= t_end)]), at, \
        wanted > _MOST_SAMPLES


def _jumps(look, points, t_end: float) -> list[tuple] | None:
    """Every jump of ``look`` seen on ``points``, as the times before and after
    it and the values there; None when there are too many."""
    values = np.array([look(float(t)) for t in points])
    size = np.ptp(np.where(np.isfinite(values), values, 0.0), axis=0)
    size = np.where(size > 0, size, np.inf)
    change = np.abs(np.diff(values, axis=0)) / size
    moves = np.flatnonzero((change > 1e-9).any(axis=1))
    if (change[moves] > 0.5).any(axis=1).sum() \
            > min(len(points) / 4, _MOST_JUMPS):
        return None                             # nothing to be seen in this
    found: list[tuple] = []
    stack = [(float(points[i]), float(points[i + 1]), values[i], values[i + 1])
             for i in moves[::-1]]              # the first one on top
    lag = 1
    while stack:
        a, b, fa, fb = stack.pop()
        first = np.abs(fb - fa) / size
        lo, hi, flo, fhi = a, b, fa, fb
        tol = max(1e-10 * t_end, 4096 * np.spacing(b))
        # Jumps mostly repeat: look first where the last ones say.
        for n in (lag, *(k for k in (1, 2, 3, 4) if k != lag)):
            if b - a < 8 * tol or len(found) < 2 * n:
                continue
            guess = 2 * found[-n][1] - found[-2 * n][1]
            # Each of the last ones is known to within tol.
            p, q = max(a, guess - 4 * tol), min(b, guess + 4 * tol)
            if not a < guess < b:
                continue
            before = fa if p == a else look(p)
            after = fb if q == b else look(q)
            if (np.abs(before - fa) / size <= 0.1 * first + 1e-9).all() \
                    and (np.abs(after - fb) / size <= 0.1 * first + 1e-9).all():
                lo, hi, flo, fhi = p, q, before, after
                lag = n
                break
        while hi - lo > tol:
            mid = 0.5 * (lo + hi)
            fmid = look(mid)
            left, right = np.abs(fmid - flo) / size, np.abs(fhi - fmid) / size
            if left.max() >= right.max():
                hi, fhi, now = mid, fmid, left
            else:
                lo, flo, now = mid, fmid, right
            if not (now > np.maximum(0.1 * first, 1e-9)).any():
                break                           # it only runs steeply here
        else:
            found.append((lo, hi, flo, fhi))
            if len(found) > _MOST_JUMPS:
                return None
            # Another jump beside it, when what is left is not smooth.
            for p, q, fp, fq in ((a, lo, fa, flo), (hi, b, fhi, fb)):
                if q - p > tol and (np.abs(fq - fp) / size > 0.1 * first
                                    + 1e-9).any():
                    stack.append((p, q, fp, fq))
    return found

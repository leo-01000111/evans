"""
Run the same lines in GNU Octave and in Evans and list where they differ.

    python tools/compare_octave.py [--octave PATH] [--report FILE] [words ...]
    python tools/compare_octave.py --record

The lines are the examples in Evans' own help pages and the one-line cases in
``tools/octave_cases.m``. Each case runs alone, in an empty workspace, in both
programs; afterwards every variable is compared by size, value and text.
Octave is not always right (it is another program that aims at the same
language), so a difference is a question to settle, not a bug by itself.
Known differences, with the reason, are in ``tools/octave_known.txt``.

Needs Octave with its control and signal packages. The machines that run the
tests do not have it, so ``--record`` writes Octave's answers to the one-line
cases on which the two agree to ``tests/fixtures/octave_answers.json``, and
``tests/golden/test_octave_answers.py`` compares Evans with those.
"""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import warnings
from pathlib import Path

os.environ.setdefault("PYQTGRAPH_QT_LIB", "PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("MPLBACKEND", "Agg")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import numpy as np  # noqa: E402
from scipy.io import loadmat  # noqa: E402

PAGES = ROOT / "src" / "evans" / "help" / "pages"
CASES = ROOT / "tools" / "octave_cases.m"
KNOWN = ROOT / "tools" / "octave_known.txt"
RECORD = ROOT / "tests" / "fixtures" / "octave_answers.json"
DEFAULT_OCTAVE = ("C:/Program Files/GNU Octave/Octave-11.3.0/mingw64/bin/"
                  "octave-cli.exe")
#: Examples that wait for someone, change the machine or draw random numbers.
NOT_RUN = re.compile(
    r"\b(input|keyboard|pause|uiwait|waitforbuttonpress|ginput|msgbox|"
    r"questdlg|inputdlg|uigetfile|uiputfile|uigetdir|listdlg|errordlg|"
    r"warndlg|helpdlg|system|dos|unix|exit|quit|web|winopen|sound|soundsc|"
    r"rand|randn|randi|randperm|tic|toc|clock|now|datetime\(\)|cputime|"
    r"open_system|new_system|load_system|sim|slider|uicontrol|uifigure|"
    r"timer|parfor|edit|diary|movefile|delete|rmdir)\b")
#: Not recorded, as the answer depends on the machine: a path's separator, and
#: vectors whose sign the linear algebra library is free to choose.
VARIES = re.compile(r"fullfile|\b(null|orth|schur|hess)\(|"
                    r"\][ ]*=[ ]*(eig|svd|qr)\(")
CHUNK = 40
#: Drawing is slow in Octave without a screen and has no values to compare.
STUBS = """figure plot plot3 semilogx semilogy loglog axis subplot grid title
xlabel ylabel zlabel legend hold close surf mesh contour contourf bar barh
hist stairs stem area fill patch pie polar quiver scatter errorbar line text
drawnow print saveas colorbar colormap axes gca gcf clf cla set xlim ylim
sgtitle view shading fplot ezplot rlocus sgrid zgrid""".split()
STUBS.remove("rlocus")
STUBS.remove("set")

RUNNER = r"""
function octave_runner(folder, first, last)
  more off; warning('off', 'all');
  set(0, 'defaultfigurevisible', 'off');
  for p = {'control', 'signal', 'statistics', 'datatypes'}
    try, pkg('load', p{1}); end
  end
  addpath(fullfile(folder, 'stubs'));
  for k = first:last
    code = fileread(fullfile(folder, sprintf('case%04d.m', k)));
    r = run_one_(code);
    save('-v7', fullfile(folder, sprintf('oct%04d.mat', k)), 'r');
  end
end

function r__ = run_one_(code__)
  err__ = '';
  try
    shown__ = evalc(code__);
  catch e__
    err__ = e__.message;
  end
  names__ = who;
  vars__ = {};
  for i__ = 1:numel(names__)
    n__ = names__{i__};
    if numel(n__) > 2 && strcmp(n__(end-1:end), '__'), continue, end
    try
      vars__{end+1} = plain_(n__, eval(n__));
    end
  end
  r__ = struct('error', err__, 'vars', {vars__});
end

function v = plain_(name, x)
  v = struct('name', name, 'class', class(x), 'size', size(x), 'kind', '', 'value', []);
  if isa(x, 'lti')
    v.kind = 'lti';
    w = [0.1 0.7 3];
    if x.Ts > 0, w = w / x.Ts / 3; end
    v.value = freqresp(x, w);
  elseif isnumeric(x) || islogical(x)
    v.kind = 'num'; v.value = double(full(x));
  elseif ischar(x)
    v.kind = 'text'; v.value = x;
  elseif iscell(x)
    v.kind = 'cell'; v.value = cellfun(@(c) plain_('', c), x(:)', 'UniformOutput', false);
  elseif isstruct(x) && numel(x) == 1
    f = fieldnames(x); c = cell(1, numel(f));
    for i = 1:numel(f), c{i} = plain_(f{i}, x.(f{i})); end
    v.kind = 'struct'; v.value = c;
  end
end
"""


OPENS = re.compile(r"^(for|while|if|switch|try|function|classdef|parfor|"
                   r"unwind_protect|methods|properties)\b")
NAMED = re.compile(r"^([A-Za-z]\w*(\.\w+|\([^=]*\)|\{[^=]*\})*|\[[^=]*\])\s*"
                   r"=[^=]")


def keep_answers(source: str) -> str:
    """The source with every unnamed answer kept, not only the last ``ans``."""
    if re.search(r"^\s*(function|classdef)\b", source, re.M):
        return source
    out, depth, n = [], 0, 0
    for line in source.splitlines():
        code = line.strip()
        flat = depth == 0 and not OPENS.match(code)
        if OPENS.match(code) and not re.search(r"\bend\w*\s*;?$", code):
            depth += 1
        elif re.match(r"end\w*\b", code) and depth:
            depth -= 1
        out.append(line)
        whole = all(code.count(a) == code.count(b)
                    for a, b in ("()", "[]", "{}")) and "..." not in code
        if (flat and whole and re.match(r"[A-Za-z\[(~\d-]", code)
                and not NAMED.match(code) and re.search(r"[(\d'\]]", code)):
            n += 1
            out.append(f"if exist('ans', 'var') == 1, shown{n} = ans; end")
    return "\n".join(out) + "\n"


def cases(words: list[str]):
    """(name, source) of every case, optionally only those naming a word."""
    out = []
    for page in sorted(PAGES.glob("*.md")):
        text = page.read_text(encoding="utf-8")
        for i, block in enumerate(re.findall(r"```matlab\n(.*?)```", text,
                                             re.S)):
            out.append((f"help/{page.stem}" + (f"#{i + 1}" if i else ""),
                        keep_answers(block)))
    section = ""
    for n, line in enumerate(CASES.read_text("utf-8").splitlines(), 1):
        if line.startswith("%"):
            section = line.strip("% ")
        elif line.strip():
            out.append((f"{section}:{n}", line))
    out = [(n, s) for n, s in out if not NOT_RUN.search(s)]
    if words:
        out = [(n, s) for n, s in out if any(w in n or w in s for w in words)]
    return out


def run_octave(octave: str, folder: Path, count: int) -> None:
    (folder / "octave_runner.m").write_text(RUNNER, encoding="utf-8")
    stubs = folder / "stubs"
    stubs.mkdir(exist_ok=True)
    for name in STUBS:
        (stubs / f"{name}.m").write_text(
            f"function varargout = {name}(varargin)\n"
            f"  varargout = repmat({{[]}}, 1, nargout);\nend\n",
            encoding="utf-8")
    work = folder / "work"
    work.mkdir(exist_ok=True)
    # An interrupted run goes on after the last case it answered.
    first = 1 + max((int(p.stem[3:]) for p in folder.glob("oct*.mat")),
                    default=0)
    while first <= count:
        last = min(first + CHUNK - 1, count)
        call = (f"addpath('{folder.as_posix()}'); "
                f"octave_runner('{folder.as_posix()}', {first}, {last});")
        with contextlib.suppress(subprocess.TimeoutExpired):
            subprocess.run([octave, "--no-gui", "--quiet", "--norc", "--eval",
                            call], cwd=work, timeout=90, text=True,
                           stdin=subprocess.DEVNULL, capture_output=True)
        done = [k for k in range(first, last + 1)
                if (folder / f"oct{k:04d}.mat").is_file()]
        # A case that ended Octave itself is skipped; go on after it.
        first = (done[-1] + 1 if done else first) + (len(done) < last - first
                                                     + 1)
        print(f"\rOctave {min(first - 1, count)}/{count}", end="", flush=True)
    print()


def octave_values(folder: Path, k: int):
    path = folder / f"oct{k:04d}.mat"
    if not path.is_file():
        return None
    r = loadmat(path, simplify_cells=False)["r"][0, 0]

    def plain(v):
        v = v[0, 0]
        kind = str(v["kind"][0]) if v["kind"].size else ""
        value = v["value"]
        if kind in ("cell", "struct"):
            value = [plain(c) for c in value.ravel()] if value.size else []
        elif kind == "text":
            value = "\n".join(map(str, value))
        return dict(name=str(v["name"][0]) if v["name"].size else "",
                    cls=str(v["class"][0]), size=tuple(map(int, v["size"][0])),
                    kind=kind, value=value)

    error = str(r["error"][0]) if r["error"].size else ""
    return error, {p["name"]: p for p in map(plain, r["vars"].ravel())}


def evans_values(source: str, wanted):
    from evans.console import Interpreter
    it = Interpreter()
    with contextlib.redirect_stdout(io.StringIO()), \
            contextlib.redirect_stderr(io.StringIO()), \
            warnings.catch_warnings(), np.errstate(all="ignore"):
        warnings.simplefilter("ignore")
        result = it.run_matlab(source)
        error = next((str(r.error) for r in result if not r.ok), "")
        rt = it._matlab_runtime()
        call = lambda f, *a: rt.call(  # noqa: E731
            rt.lookup(f, rt.ns, rt.ns, dispatch=False), a, nargout=1)

        def plain(name, x, like):
            out = dict(name=name, cls=str(call("class", x)), size=tuple(
                int(n) for n in np.ravel(call("size", x))), kind="", value=None)
            if hasattr(x, "frequency_response"):
                w = np.array([0.1, 0.7, 3.0])
                if x.dt not in (None, 0, True):
                    w = w / x.dt / 3
                s = 1j * w if not x.dt else np.exp(1j * w * float(x.dt))
                out.update(kind="lti", value=x(s, squeeze=False))
            elif out["cls"] in ("char", "string"):
                rows = getattr(x, "rows", x if isinstance(x, list) else [x])
                out.update(kind="text", value="\n".join(map(str, rows)))
            elif out["cls"] == "cell":
                out.update(kind="cell", value=[
                    plain("", v, None) for v in _cells(x)])
            elif out["cls"] == "struct" and isinstance(x, dict):
                out.update(kind="struct", value=[
                    plain(k, v, None) for k, v in x.items()])
            elif isinstance(x, (bool, int, float, complex, np.ndarray,
                                np.generic)) or hasattr(x, "toarray"):
                x = x.toarray() if hasattr(x, "toarray") else x
                out.update(kind="num", value=np.asarray(x))
            return out

        values = {}
        names = it.variables()
        for name in wanted:
            if name not in names:
                continue
            try:
                values[name] = plain(name, names[name], None)
            except Exception as exc:                       # noqa: BLE001
                values[name] = dict(name=name, cls="?", size=(), kind="?",
                                    value=repr(exc))
    return error, values


def _cells(x):
    rows = list(x)
    if rows and all(isinstance(r, list) and type(r) is not type(x)
                    for r in rows):                    # rows of a matrix cell
        return [r[j] for j in range(len(rows[0])) for r in rows]
    return rows


def difference(o, e, tol) -> str:
    """Why two values differ, or an empty string."""
    if o["kind"] == "" or e["kind"] == "":
        return ""
    if o["kind"] != e["kind"]:
        if {o["kind"], e["kind"]} <= {"text", "cell"}:
            return ""                               # string array, cellstr
        return f"kind {o['cls']} / {e['cls']}"
    if o["kind"] == "text":
        return "" if o["value"] == e["value"] else "text"
    if o["kind"] in ("cell", "struct"):
        a, b = o["value"], e["value"]
        if o["kind"] == "struct":
            a = sorted(a, key=lambda v: v["name"])
            b = sorted(b, key=lambda v: v["name"])
            if [v["name"] for v in a] != [v["name"] for v in b]:
                return "fields"
        elif len(a) != len(b):
            return "count"
        for x, y in zip(a, b, strict=True):
            why = difference(x, y, tol)
            if why:
                return f"in {o['kind']}: {why}"
        return ""
    a, b = np.asarray(o["value"]), np.asarray(e["value"])
    if o["kind"] == "lti":
        if a.size != b.size:
            return "size"
        a, b = a.ravel(), b.ravel()
    else:
        if o["size"] != e["size"]:
            return f"size {o['size']} / {e['size']}"
        if o["cls"] != e["cls"]:
            return f"class {o['cls']} / {e['cls']}"
        if a.size == 0:
            return ""
        a, b = a.reshape(o["size"]), b.reshape(o["size"])
    try:
        a, b = a.astype(complex), b.astype(complex)
    except (TypeError, ValueError):
        return "not numeric"
    scale = np.nanmax(np.abs(np.where(np.isfinite(a), a, 0))) if a.size else 0
    same = np.isclose(a, b, rtol=tol, atol=tol * max(scale, 1e-300),
                      equal_nan=True)
    return "" if same.all() else "value"


def short(v) -> str:
    if v["kind"] in ("cell", "struct"):
        return "{" + ", ".join(f"{c['name']}{'=' if c['name'] else ''}"
                               f"{short(c)}" for c in v["value"][:6]) + "}"
    with np.printoptions(precision=7, linewidth=200, threshold=12):
        text = str(v["value"]).replace("\n", " ")
    return f"{v['cls']} {v['size']} {text}"[:260]


def packed(v: dict) -> dict:
    """An Octave value as JSON; numbers keep 12 digits."""
    kind, value = v["kind"], v["value"]
    if kind in ("cell", "struct"):
        value = [packed(c) for c in value]
    elif kind in ("num", "lti"):
        flat = np.asarray(value).ravel()
        parts = [flat.real, flat.imag] if np.iscomplexobj(flat) else [flat]
        value = [[f"{float(x):.12g}" for x in p] for p in parts]
        value.append(list(np.shape(v["value"])))
    elif kind == "":
        value = None
    return dict(name=v["name"], cls=v["cls"], size=list(v["size"]),
                kind=kind, value=value)


def unpacked(v: dict) -> dict:
    kind, value = v["kind"], v["value"]
    if kind in ("cell", "struct"):
        value = [unpacked(c) for c in value]
    elif kind in ("num", "lti"):
        *parts, shape = value
        parts = [np.array(p, float) for p in parts]
        value = parts[0]
        if len(parts) == 2:
            value = np.empty(parts[0].shape, complex)
            value.real, value.imag = parts
        value = value.reshape(shape)
    return dict(v, size=tuple(v["size"]), value=value)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    parser.add_argument("words", nargs="*")
    parser.add_argument("--octave", default=DEFAULT_OCTAVE)
    parser.add_argument("--report", default="")
    parser.add_argument("--keep", default="", help="keep Octave's answers in "
                        "this folder and use them again")
    parser.add_argument("--tol", type=float, default=1e-6)
    parser.add_argument("--record", action="store_true", help="write the "
                        "answers the two agree on for the tests")
    args = parser.parse_args()
    known = set()
    if KNOWN.is_file():
        known = {line.split()[0] for line in
                 KNOWN.read_text("utf-8").splitlines()
                 if line.strip() and not line.startswith("#")}
    todo = cases(args.words)
    folder = Path(args.keep or tempfile.mkdtemp(prefix="octave_")).resolve()
    folder.mkdir(parents=True, exist_ok=True)
    texts = [s for _, s in todo]
    stamp = folder / "sources.txt"
    joined = "\0".join(texts) + RUNNER
    if not stamp.is_file() or stamp.read_text("utf-8") != joined:
        for old in folder.glob("*.mat"):
            old.unlink()
        for k, source in enumerate(texts, 1):
            (folder / f"case{k:04d}.m").write_text(source, encoding="utf-8")
        stamp.write_text(joined, encoding="utf-8")
    run_octave(args.octave, folder, len(todo))
    here, lines = os.getcwd(), []
    counts = dict(same=0, different=0, known=0, octave_only=0, evans_only=0,
                  neither=0, no_answer=0)
    values = 0
    record = {}
    os.chdir(tempfile.mkdtemp(prefix="evans_"))
    try:
        for k, (name, source) in enumerate(todo, 1):
            answer = octave_values(folder, k)
            if answer is None:
                counts["no_answer"] += 1
                continue
            oerr, ovars = answer
            eerr, evars = evans_values(source, ovars)
            why = [f"  {n}: {d}\n    Octave {short(ovars[n])}\n    Evans  "
                   f"{short(evars[n])}" for n in ovars if n in evars
                   and (d := difference(ovars[n], evars[n], args.tol))]
            if oerr and why:
                why = []                    # later lines may have changed it
            values += len(set(ovars) & set(evars))
            kind = ("different" if why else "neither" if oerr and eerr else
                    "evans_only" if oerr else "octave_only" if eerr
                    else "same")
            if name in known and kind in ("different", "octave_only"):
                kind = "known"
            counts[kind] += 1
            if (kind == "same" and ":" in name and name not in known
                    and not VARIES.search(source)):
                shared = [packed(v) for n, v in ovars.items()
                          if n in evars and v["kind"]]
                if shared:
                    record.setdefault(name.split(":")[0], {})[source] = shared
            if kind in ("different", "octave_only", "neither", "evans_only"):
                head = f"[{kind}] {name}"
                body = source.strip() if len(source) < 700 else "(long)"
                lines.append("\n".join([head, body, *why] + (
                    [f"  Octave error: {oerr}"] if oerr else []) + (
                    [f"  Evans error: {eerr}"] if eerr else [])))
    finally:
        os.chdir(here)
    if args.record:
        rows = [f" {json.dumps(section)}: {{\n" + ",\n".join(
            f"  {json.dumps(s)}: {json.dumps(v, separators=(',', ':'))}"
            for s, v in answers.items()) + "\n }"
            for section, answers in record.items()]
        RECORD.write_text("{\n" + ",\n".join(rows) + "\n}\n",
                          encoding="utf-8", newline="\n")
    order = {"[dif": 0, "[oct": 1, "[nei": 2, "[eva": 3}
    lines.sort(key=lambda s: order[s[:4]])
    head = f"{len(todo)} cases, {values} variables compared; " + ", ".join(
        f"{k} {v}" for k, v in counts.items())
    if args.report:
        Path(args.report).write_text(head + "\n\n" + "\n\n".join(lines),
                                     encoding="utf-8")
        print(head)
    else:
        print(head + "\n\n" + "\n\n".join(
            s for s in lines if s[:4] in ("[dif", "[oct")))
    return 1 if counts["different"] or counts["octave_only"] else 0


if __name__ == "__main__":
    raise SystemExit(main())

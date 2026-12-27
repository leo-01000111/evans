"""
MATLAB scripts, translated to Python.
=====================================
MATLAB is the app's language: the console prompt and the Script tab both
run what is typed through this translator. (Decision D4 once kept the prompt
Python, for fear of guessing at ``[1 -2]``; but the lexer below reads that
by MATLAB's own spacing rule, so there is nothing to guess.) Python still
runs — :func:`plainly_python` spots it at the prompt, and
:func:`looks_like_matlab` in a script.

This module is the front half: a lexer and a recursive-descent parser for the
part of MATLAB that control-course scripts use, emitting Python that calls the
runtime in :mod:`.matlab_runtime` for everything whose meaning differs —
``*`` as a matrix product, 1-based indexing with ``end``, ``a:b:c`` ranges,
``[y, t] = step(G)`` counting its outputs.

What is covered
---------------
Matrices ``[1 2; 3 4]`` (spaces, commas, newlines), cells ``{…}``, strings in
both quotes, ``'`` as transpose, every arithmetic and logical operator,
``a:b:c``, indexing and indexed assignment with ``end`` (including growing an
array), struct fields, ``if/elseif/else``, ``for``, ``while``, ``switch``,
``try/catch``, ``break/continue/return``, ``global`` and ``persistent``,
function handles ``@(x) …``,
local functions (with or without ``end``), command syntax (``hold on``,
``close all``), ``%`` and ``%{ … %}`` comments, ``...`` continuations, and
``;`` deciding whether a result is echoed.

What is not
-----------
Classes, ``eval``, nested functions, and symbolic
functions such as ``syms y(t)`` — the runtime says so by name rather than
failing obscurely. (Symbolic *variables* are supported; see
:mod:`.symbolic`.)
"""

from __future__ import annotations

import builtins
import fnmatch
import keyword
import re
from dataclasses import dataclass, field

# ──────────────────────────────────────────────────────────────
#  Public surface
# ──────────────────────────────────────────────────────────────


class MatlabSyntaxError(Exception):
    """A script the translator cannot read, with the MATLAB line it stopped on."""

    def __init__(self, message: str, line: int) -> None:
        super().__init__(message)
        self.message = message
        self.line = line

    def __str__(self) -> str:
        return f"line {self.line}: {self.message}"


@dataclass
class Chunk:
    """
    One top-level statement (or block), translated.

    ``matlab`` is the original text, shown at the prompt as it runs;
    ``python`` is what executes; ``lines`` maps each Python line (1-based) to
    the MATLAB line it came from, so a runtime error names the line the user
    wrote rather than the one generated for them.
    """
    matlab:   str
    python:   str
    lines:    list[int]
    first:    int
    function: bool = False


def translate(source: str, allow_classdef: bool = False) -> list[Chunk]:
    """Translate a MATLAB script into executable chunks, functions first."""
    tokens = _Lexer(_command_syntax(source, is_class_file(source))).tokens()
    program = _Parser(tokens).program()
    for stmt in program:
        if isinstance(stmt, _ClassDef) and not allow_classdef:
            raise MatlabSyntaxError(
                "classdef can only be defined in a file named after the "
                "class, on the path; call it by name from a script or the "
                "prompt", stmt.line)
    source_lines = source.splitlines()
    chunks: list[Chunk] = []
    variables = _assigned_names(program, top=True)
    cleared = frozenset(_cleared_names(program))
    local = frozenset(s.name for s in program if isinstance(s, _Function)
                      ) - _assigned_names(program)
    for group in _group(program):
        emitter = _Emitter(variables, cleared)
        emitter.functions = local
        for stmt in group:
            emitter.statement(stmt, 0)
        first = group[0].line
        last = max(_last_line(s) for s in group)
        text = "\n".join(source_lines[first - 1:last]).strip("\n")
        chunks.append(Chunk(text, emitter.code(), emitter.line_map(), first,
                            function=isinstance(group[0], _Function)))
    # MATLAB lets a script call local functions defined at its bottom; Python
    # needs them defined first.
    chunks.sort(key=lambda c: not c.function)
    return chunks


_CLASS_FILE = re.compile(r"\A(?:[ \t]*(?:[%#][^\n]*)?\n)*[ \t]*classdef\b")


def is_class_file(source: str) -> bool:
    """Whether a file's first statement is ``classdef``."""
    return bool(_CLASS_FILE.match(source.lstrip(chr(0xfeff))))


def to_python(source: str) -> str:
    """The whole translation as one Python source — for reading and tests."""
    return "\n".join(c.python for c in translate(source))


_MATLAB_MARKERS = (
    re.compile(r"^\s*%", re.M),
    re.compile(r"^\s*(end|endif|endfor|endwhile|endfunction)\s*;?\s*(%.*)?$",
               re.M),
    re.compile(r"^\s*(function|elseif|switch|otherwise)\b", re.M),
    re.compile(r";\s*(%.*)?$", re.M),
    re.compile(r"[\w)\]]\s*\.?\^"),
    re.compile(r"\[[^\],\n]*[\w.)]\s+[-+]?[\w.(]"),
    re.compile(r"~="),
    re.compile(r"\.[*/^]"),
    re.compile(r"^\s*(hold|grid|clc|clear|close|format|clf)\b(\s+\w+)?\s*;?\s*$",
               re.M),
    re.compile(r"\b(disp|fprintf|num2str|sprintf)\s*\("),
    re.compile(r"^\s*for\s+\w+\s*=", re.M),
    re.compile(r"^\s*(if|while)\b[^:\n]*$", re.M),
)

_PYTHON_MARKERS = (
    # A name must follow: "class(x)", "lambda = 2" and "def = 3" are MATLAB.
    re.compile(r"^\s*((def|import|from|class|elif|with)[ \t]+[A-Za-z_]"
               r"|(elif|with)[ \t]*\()", re.M),
    re.compile(r"^\s*(if|for|while|else|try|except)\b.*:\s*(#.*)?$", re.M),
    re.compile(r"\*\*"),
    re.compile(r"^\s*#", re.M),
    re.compile(r"\bprint\s*\("),
    re.compile(r"\bnp\.\w"),
)


def looks_like_matlab(source: str) -> bool:
    """
    Guess the language of a script.

    Some MATLAB is also valid Python — ``s^2`` parses, as bitwise XOR — so
    "does it parse?" is not the test. Count the habits each language has and
    the other does not; parsing only breaks a tie.
    """
    matlab = sum(bool(p.search(source)) for p in _MATLAB_MARKERS)
    python = sum(bool(p.search(source)) for p in _PYTHON_MARKERS)
    if matlab != python:
        return matlab > python
    # A tie is MATLAB's, the app's language — unless only Python reads it.
    try:
        translate(source)
        return True
    except MatlabSyntaxError:
        return not _parses_as_python(source)


#: Spellings MATLAB has no use for — a line with one is meant as Python.
_PYTHON_ONLY = (
    re.compile(r"^\s*((def|import|from|class|elif|with|lambda|async|await)"
               r"[ \t]+[A-Za-z_*]|(elif|with)[ \t]*\()", re.M),
    re.compile(r"^\s*(if|for|while|else|try|except|finally)\b.*:\s*(#.*)?$",
               re.M),
    re.compile(r"\*\*"),
    re.compile(r"\bprint\s*\("),
)


def plainly_python(source: str) -> bool:
    """
    Whether a prompt line is Python rather than MATLAB.

    The prompt speaks MATLAB, but Python still works there for whoever
    types it: a line that parses as Python and uses something only Python
    has — ``import``, ``def``, a block's ``:``, ``**`` — runs as Python.
    """
    return any(p.search(source) for p in _PYTHON_ONLY) \
        and _parses_as_python(source)


def incomplete(source: str) -> bool:
    """
    Whether ``source`` is the start of a MATLAB statement still being typed:
    a block not yet closed with ``end``, or a bracket not yet closed. The
    prompt keeps collecting lines until it is whole.
    """
    try:
        translate(source)
    except MatlabSyntaxError as exc:
        return "never closed" in exc.message \
            or exc.message.startswith("unclosed")
    return False


def translates(source: str) -> bool:
    """Whether ``source`` is MATLAB code that can be read as it stands."""
    try:
        translate(source)
    except MatlabSyntaxError:
        return False
    return True


def _parses_as_python(source: str) -> bool:
    import ast
    try:
        ast.parse(source)
        return True
    except SyntaxError:
        return False


# ──────────────────────────────────────────────────────────────
#  Command syntax:  hold on  →  hold('on')
# ──────────────────────────────────────────────────────────────

_KEYWORDS = {
    "if", "elseif", "else", "end", "for", "while", "switch", "case",
    "otherwise", "function", "return", "break", "continue", "try", "catch",
    "global", "persistent", "endif", "endfor", "endwhile", "endfunction",
    "endswitch", "end_try_catch", "parfor", "classdef",
}

_COMMAND = re.compile(
    r"^(?P<indent>\s*)(?P<name>[A-Za-z_]\w*)[ \t]+"
    # ``cd ..``, ``cd .`` and ``ls ./sub``: a relative folder starts with a
    # dot, which elsewhere would begin an operator such as ``.*``.
    r"(?P<args>\.{1,2}(?=[/\\\s;,%]|$)[^;,%\n]*?"
    r"|(?![-+*/^\\=<>&|~:.]\s|=|\()[A-Za-z0-9'\-][^;,%\n]*?)"
    r"\s*(?P<end>[;,]?)\s*(?P<comment>%.*)?$")

#: ``cd /home/me``, ``save /tmp/x.mat a`` and ``load ~/x.mat``: after a
#: command that takes a file, a slash starts a path, not a division.
_PATH_COMMAND = re.compile(
    r"^(?P<indent>\s*)(?P<name>cd|ls|dir|load|save|open|edit|run|type|delete"
    r"|mkdir|rmdir|addpath|rmpath|copyfile|movefile|diary|load_system"
    r"|open_system)[ \t]+"
    r"(?P<args>(?:~?/(?=\S)|~?/?(?=\s*(?:[;,%]|$)))[^;,%\n]*?)"
    r"\s*(?P<end>[;,]?)\s*(?P<comment>%.*)?$")


_DECLARATION_BLOCK = re.compile(r"^\s*(properties|events|enumeration)\b")

#: The line that opens a function's ``arguments`` block.
_ARGUMENTS_BLOCK = re.compile(
    r"^\s*arguments\s*(\(\s*\w+(\s*,\s*\w+)*\s*\)\s*)?([%#].*)?$")

#: ``syms x(t) u(x, t)``: the commas are inside a function's brackets.
_SYMS = re.compile(r"^(?P<indent>\s*)syms[ \t]+(?P<args>[A-Za-z][^;%]*?)"
                   r"\s*(?P<end>;?)\s*(?P<comment>%.*)?$")
#: ``syms a b ...`` and the lines it goes on over.
_SYMS_CONTINUED = re.compile(
    r"^[ \t]*syms[ \t][^\n%;']*?\.\.\.[^\n]*\n"
    r"(?:[^\n%;']*?\.\.\.[^\n]*\n)*[^\n]*", re.M)


def _join_syms(m: re.Match) -> str:
    """The statement on one line, with blank ones to keep the numbering."""
    lines = m.group().split("\n")
    joined = " ".join(re.sub(r"\.\.\..*", "", x).rstrip() if k < len(lines) - 1
                      else x.strip() for k, x in enumerate(lines))
    return joined + "\n" * (len(lines) - 1)


_SYMS_WORD = re.compile(r"\[[^\]]*\]|\w+\s*\([^)]*\)|[^\s,]+")


def _command_syntax(source: str, class_file: bool = False) -> str:
    """
    Rewrite MATLAB's command form into a call, line by line.

    MATLAB reads ``name word word`` as ``name('word', 'word')``. The test is
    lexical, the way MATLAB's own is: a name, whitespace, then something that
    neither assigns nor starts a binary operator followed by a space.
    """
    source = _SYMS_CONTINUED.sub(_join_syms, source)
    out = []
    assigned: set[str] = set()
    in_block_comment = False
    declaring = False
    #: Brackets open where the line starts, and whether it continues the
    #: line before: neither is the start of a statement, so ``c d`` there is
    #: two elements of a matrix and not the command ``c('d')``.
    depth, continued = 0, False
    #: Whether an ``arguments`` block may open here (only comments since the
    #: function's own line, or since another such block).
    heading = False
    for line in source.splitlines():
        stripped = line.strip()
        if stripped in ("%{", "#{"):
            in_block_comment = True
        if in_block_comment:
            out.append(line)
            if stripped in ("%}", "#}"):
                in_block_comment = False
            continue
        if class_file:
            # ``Name double = 0`` in a properties block is a declaration, not
            # the command ``Name('double')``.
            if declaring:
                declaring = not re.match(r"^\s*end\b", line)
                out.append(line)
                continue
            if _DECLARATION_BLOCK.match(line):
                declaring = True
                out.append(line)
                continue
        if heading == "block":           # ``x double = 3`` declares x
            if re.match(r"^\s*end\b", line):
                heading = True
            out.append(line)
            continue
        if stripped and stripped[0] not in "%#" and not depth \
                and not continued:
            if heading and _ARGUMENTS_BLOCK.match(line):
                heading = "block"
                out.append(line)
                continue
            heading = bool(re.match(r"function\b", stripped))
        syms = None if depth or continued else _SYMS.match(line)
        if syms and "=" not in syms.group("args"):
            words = [re.sub(r"\s+", " ", w) for w in _SYMS_WORD.findall(
                syms.group("args").replace("'", ""))]
            comment = syms.group("comment")
            out.append(f"{syms.group('indent')}syms("
                       f"{', '.join(map(repr, words))}){syms.group('end')}"
                       + (f" {comment}" if comment else ""))
            continue
        segments, left, more = _segments(line, depth)
        if not depth and not continued:
            assigned.update(_ASSIGNED.findall(line))
        parts = []
        for k, seg in enumerate(segments):
            if k == 0 and (depth or continued):
                parts.append(seg)
                continue
            parts.append(_command_form(seg, assigned))
            if k == len(segments) - 1 and parts[-1] != seg:
                left, more = 0, False     # its brackets were a command's text
        depth, continued = left, more
        out.append("".join(parts))
    return "\n".join(out)


def command_at_end(source: str) -> str | None:
    """
    The command whose words the end of ``source`` is typing, as in
    ``hold on`` or ``x = 1; format long``; ``None`` where the last word is
    part of an expression. For the editors: words are text, not names.
    """
    head, _, line = source.rpartition("\n")
    segments, _depth, _more = _segments(line)
    last = segments[-1]
    if _SYMS.match(last):
        name = "syms"
    elif _command_form(last) != last:
        name = re.match(r"\s*(\w+)", last).group(1)
    else:
        return None
    # A row of a matrix, or a line that goes on, is not a statement.
    if len(segments) == 1 and head and not _command_syntax(
            f"{head}\nhold on").endswith("\nhold('on')"):
        return None
    return name


#: Names given a value on a line: ``load /2`` then divides.
_ASSIGNED = re.compile(r"(?:^|[;,])\s*([A-Za-z_]\w*)\s*=(?!=)")


def _command_form(segment: str, assigned: set[str] = frozenset()) -> str:
    m = _COMMAND.match(segment)
    if not m:
        m = _PATH_COMMAND.match(segment)
        if m and (not m.group("args") or m.group("name") in assigned):
            return segment
    if not m or m.group("name") in _KEYWORDS:
        return segment
    # A quoted argument is one word, spaces and all: ``disp 'hello world'``.
    words = []
    for w in re.findall(r"'[^']*'(?=\s|$)|\S+", m.group("args")):
        if len(w) >= 2 and w[0] == w[-1] == "'" and "'" not in w[1:-1]:
            words.append(w[1:-1])
        elif "'" in w[1:-1]:
            return segment
        else:
            words.append(w.strip("'"))
    args = ", ".join(repr(w) for w in words)
    comment = f" {m.group('comment')}" if m.group("comment") else ""
    return (f"{m.group('indent')}{m.group('name')}({args})"
            f"{m.group('end')}{comment}")


def _segments(line: str, depth: int = 0) -> tuple[list[str], int, bool]:
    """
    Split a line at its top-level ``;`` and ``,`` (each kept with its
    statement), stopping at a comment — so ``clc; close all`` is two
    statements, each of which may be in command form. ``depth`` is how many
    brackets are open where the line starts; also returned are how many are
    open where it ends, and whether it ends in ``...``.
    """
    segments, start, quote, continued = [], 0, None, False
    doubled = False
    for k, ch in enumerate(line):
        if quote:
            if doubled:                      # the second of ``''``
                doubled = False
            elif ch == quote:
                if line.startswith(quote, k + 1):
                    doubled = True
                else:
                    quote = None
            continue
        if ch == '"' or (ch == "'" and not (k and (line[k - 1].isalnum()
                                                   or line[k - 1] in ")]}_.'"))):
            quote = ch
        elif ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth = max(depth - 1, 0)
        elif ch in "%#":
            break
        elif line.startswith("...", k):
            continued = True
            break
        elif ch in ";," and depth == 0:
            segments.append(line[start:k + 1])
            start = k + 1
    segments.append(line[start:])
    return segments, depth, continued


# ──────────────────────────────────────────────────────────────
#  Lexer
# ──────────────────────────────────────────────────────────────

@dataclass
class _Tok:
    kind:  str          # num str id kw op sep end-of-file
    text:  str
    line:  int
    space_before: bool = False
    dq: bool = False    # a "double-quoted" string, not a char vector


_NUMBER = re.compile(
    r"(\d+(\.(?![*/^\\'])\d*)?|\.\d+)([eEdD][+-]?\d+)?([ij](?![\w]))?")
_IDENT = re.compile(r"[A-Za-z_]\w*")
_OPS = (".^", ".*", "./", ".\\", ".'", "==", "~=", "!=", "<=", ">=", "&&",
        "||", "+", "-", "*", "/", "\\", "^", "<", ">", "&", "|", "~", "!",
        "=", ":", "(", ")", "[", "]", "{", "}", ".", "@", ",", ";", "?")
_VALUE_END = {"num", "str", "id"}


class _Lexer:
    def __init__(self, source: str) -> None:
        self.src = source
        self.i = 0
        self.line = 1
        self.out: list[_Tok] = []
        self.stack: list[str] = []
        self._anon_close: set[int] = set()

    # helpers --------------------------------------------------------------

    def _prev_is_value(self) -> bool:
        if not self.out:
            return False
        t = self.out[-1]
        if len(self.out) - 1 in self._anon_close:
            return False                # ``@(x) x+1``: the body follows
        if t.kind in _VALUE_END:
            return True
        if t.kind == "kw" and t.text == "end" and self.stack:
            return True
        return t.kind == "op" and t.text in (")", "]", "}", "'", ".'")

    def _in_matrix(self) -> bool:
        return bool(self.stack) and self.stack[-1] in "[{"

    def _emit(self, kind: str, text: str, space: bool = False) -> None:
        self.out.append(_Tok(kind, text, self.line, space))

    def _error(self, message: str):
        raise MatlabSyntaxError(message, self.line)

    # main loop ------------------------------------------------------------

    def tokens(self) -> list[_Tok]:
        src = self.src
        space = False
        at_line_start = True
        while self.i < len(src):
            c = src[self.i]

            if at_line_start:
                end = src.find("\n", self.i)
                end = len(src) if end < 0 else end
                if src[self.i:end].strip() in ("%{", "#{"):
                    self._skip_block_comment()
                    continue
                at_line_start = False

            if c == "\n":
                self.i += 1
                if self._in_matrix():
                    if not (self.out and self.out[-1].text in (";", "[", "{")):
                        self._emit("op", ";")
                elif not self.stack:
                    self._emit("sep", "\n")
                self.line += 1
                at_line_start = True
                space = False
                continue

            if c in " \t\r":
                self.i += 1
                space = True
                continue

            if src.startswith("...", self.i):
                nl = src.find("\n", self.i)
                self.i = len(src) if nl < 0 else nl + 1
                self.line += 1
                space = True
                continue

            if c in "%#":
                nl = src.find("\n", self.i)
                self.i = len(src) if nl < 0 else nl
                continue

            # Inside [ ] and { }, whitespace between two values separates
            # elements: [1 -2] is two numbers, [1 - 2] is one.
            if space and self._in_matrix() and self._prev_is_value() \
                    and self._starts_value(c):
                self._emit("op", ",")

            if c == "'" :
                if self._prev_is_value() and not space:
                    self.i += 1
                    self._emit("op", "'")
                else:
                    self._string("'")
                space = False
                continue
            if c == '"':
                self._string('"')
                space = False
                continue

            m = _NUMBER.match(src, self.i)
            if m and (c.isdigit() or (c == "." and src[self.i + 1:self.i + 2]
                                      .isdigit())):
                self.i = m.end()
                self._emit("num", m.group(0), space)
                space = False
                continue

            m = _IDENT.match(src, self.i)
            if m:
                word = m.group(0)
                self.i = m.end()
                if word in _KEYWORDS and not (word == "end" and self.stack):
                    self._emit("kw", word, space)
                elif word == "end":
                    self._emit("kw", "end", space)
                else:
                    self._emit("id", word, space)
                space = False
                continue

            for op in _OPS:
                if src.startswith(op, self.i):
                    break
            else:
                self._error(f"unexpected character {c!r}")
            self.i += len(op)
            if op in "([{":
                anon = op == "(" and self.out and self.out[-1].text == "@" \
                    and self.out[-1].kind == "op"
                self.stack.append("(@" if anon else op)
            elif op in ")]}":
                if not self.stack:
                    self._error(f"unbalanced {op!r}")
                opened = self.stack.pop()
                closer = {"(": ")", "[": "]", "{": "}"}[opened[0]]
                if op != closer:            # no later line can repair it
                    self._error(f"'{opened[0]}' is closed by '{op}'; "
                                f"it needs '{closer}'")
                if opened == "(@":
                    self._anon_close.add(len(self.out))
            if op in (",", ";") and not self.stack:
                self._emit("sep", op)
            else:
                self._emit("op", op, space)
            space = False

        if self.stack:
            self._error(f"unclosed {self.stack[-1][0]!r}")
        self._emit("sep", "\n")
        self._emit("eof", "")
        return self.out

    def _starts_value(self, c: str) -> bool:
        src, i = self.src, self.i
        nxt = src[i + 1:i + 2]
        if c.isalnum() or c in "_([{'\"@":
            return True
        if c == "." and nxt.isdigit():
            return True
        if c in "+-" and nxt not in (" ", "\t", "=") and nxt != "":
            return True
        if c in "~!" and nxt != "=":
            return True
        return False

    def _string(self, quote: str) -> None:
        src = self.src
        self.i += 1
        chars = []
        while True:
            if self.i >= len(src) or src[self.i] == "\n":
                self._error("unterminated string")
            ch = src[self.i]
            if ch == quote:
                if src[self.i + 1:self.i + 2] == quote:
                    chars.append(quote)
                    self.i += 2
                    continue
                self.i += 1
                break
            chars.append(ch)
            self.i += 1
        self._emit("str", "".join(chars))
        self.out[-1].dq = quote == '"'

    def _skip_block_comment(self) -> None:
        src = self.src
        depth = 0
        while self.i < len(src):
            end = src.find("\n", self.i)
            end = len(src) if end < 0 else end
            text = src[self.i:end].strip()
            if text in ("%{", "#{"):
                depth += 1
            elif text in ("%}", "#}"):
                depth -= 1
            self.i = end + 1
            self.line += 1
            if depth == 0:
                return
        self._error("unterminated %{ block comment")


# ──────────────────────────────────────────────────────────────
#  Syntax tree
# ──────────────────────────────────────────────────────────────

@dataclass
class _Node:
    line: int


@dataclass
class _Num(_Node):
    text: str

    @property
    def big(self) -> bool:
        """A whole number that a double cannot be sure to hold."""
        return self.text.isdigit() and int(self.text) > 2 ** 53


@dataclass
class _Str(_Node):
    value: str
    dq: bool = False


@dataclass
class _Name(_Node):
    name: str


@dataclass
class _End(_Node):
    pass


@dataclass
class _Colon(_Node):
    """A bare ``:`` as an index — all of that dimension."""


@dataclass
class _Bin(_Node):
    op: str
    left: _Node
    right: _Node


@dataclass
class _Unary(_Node):
    op: str
    operand: _Node


@dataclass
class _Postfix(_Node):
    op: str            # ' or .'
    operand: _Node


@dataclass
class _Range(_Node):
    start: _Node
    step: _Node | None
    stop: _Node


@dataclass
class _Index(_Node):
    """``x(args)`` — a call or an index; only the runtime can tell which."""
    target: _Node
    args: list[_Node]


@dataclass
class _CellIndex(_Node):
    target: _Node
    args: list[_Node]


@dataclass
class _Field(_Node):
    target: _Node
    name: str | _Node


@dataclass
class _Matrix(_Node):
    rows: list[list[_Node]]
    cell: bool = False


@dataclass
class _Lambda(_Node):
    params: list[str]
    body: _Node
    #: The handle as written, for ``func2str``.
    text: str = ""


@dataclass
class _Handle(_Node):
    name: str


@dataclass
class _SuperRef(_Node):
    """``name@Super`` — a superclass's version of a method or constructor."""
    name: str
    superclass: str


# statements ---------------------------------------------------------------

@dataclass
class _Stmt(_Node):
    end_line: int = 0


@dataclass
class _ExprStmt(_Stmt):
    expr: _Node = None
    echo: bool = True


@dataclass
class _Assign(_Stmt):
    targets: list[_Node] = field(default_factory=list)   # 1 = plain
    value: _Node = None
    echo: bool = True
    multi: bool = False


@dataclass
class _If(_Stmt):
    branches: list[tuple[_Node, list[_Stmt]]] = field(default_factory=list)
    orelse: list[_Stmt] | None = None


@dataclass
class _For(_Stmt):
    var: str = ""
    iterable: _Node = None
    body: list[_Stmt] = field(default_factory=list)


@dataclass
class _While(_Stmt):
    cond: _Node = None
    body: list[_Stmt] = field(default_factory=list)


@dataclass
class _Switch(_Stmt):
    subject: _Node = None
    cases: list[tuple[_Node, list[_Stmt]]] = field(default_factory=list)
    otherwise: list[_Stmt] | None = None


@dataclass
class _Try(_Stmt):
    body: list[_Stmt] = field(default_factory=list)
    var: str | None = None
    handler: list[_Stmt] = field(default_factory=list)


@dataclass
class _Simple(_Stmt):
    word: str = ""     # break continue return


@dataclass
class _Declare(_Stmt):
    word: str = ""     # global persistent
    names: list[str] = field(default_factory=list)


@dataclass
class _Argument(_Node):
    """One line of an ``arguments`` block."""
    name: str = ""
    #: The field, for a name-value argument ``opts.Name``; ``"?"`` stands
    #: for a class's properties (``opts.?matlab.graphics…``).
    key: str = ""
    dims: list | None = None         # a number, or None for ``:``
    cls: str = ""
    validators: list[_Node] = field(default_factory=list)
    default: _Node = None
    repeating: bool = False


@dataclass
class _Function(_Stmt):
    name: str = ""
    params: list[str] = field(default_factory=list)
    outputs: list[str] = field(default_factory=list)
    body: list[_Stmt] = field(default_factory=list)
    #: Functions defined inside this one (each closed with ``end``): they
    #: share the variables the two of them use.
    nested: list[_Function] = field(default_factory=list)
    closed: bool = False
    #: A class's constructor: its output is the object being built.
    ctor: bool = False
    #: The ``arguments`` blocks' declarations.
    arguments: list[_Argument] = field(default_factory=list)


@dataclass
class _ClassDef(_Stmt):
    name: str = ""
    attrs: dict = field(default_factory=dict)
    supers: list[str] = field(default_factory=list)
    #: (attributes, [(name, default or None, line)]) per ``properties`` block
    props: list = field(default_factory=list)
    #: (attributes, [_Function]) per ``methods`` block
    methods: list = field(default_factory=list)
    #: (name, argument nodes) per ``enumeration`` entry
    enums: list = field(default_factory=list)
    events: list[str] = field(default_factory=list)


# ──────────────────────────────────────────────────────────────
#  Parser
# ──────────────────────────────────────────────────────────────

_BLOCK_END = {"end", "endif", "endfor", "endwhile", "endfunction",
              "endswitch", "end_try_catch"}


class _Parser:
    def __init__(self, tokens: list[_Tok]) -> None:
        self.toks = tokens
        self.p = 0
        #: ``function`` at token p -> (node, token after it): trying a
        #: function as a nested one and then as a sibling must not parse
        #: the rest of the file twice over.
        self._functions: dict[int, tuple] = {}

    # token helpers ----------------------------------------------------

    @property
    def tok(self) -> _Tok:
        return self.toks[self.p]

    def _peek(self, n: int = 1) -> _Tok:
        return self.toks[min(self.p + n, len(self.toks) - 1)]

    def _advance(self) -> _Tok:
        t = self.toks[self.p]
        self.p += 1
        return t

    def _is(self, kind: str, text: str | None = None) -> bool:
        t = self.tok
        return t.kind == kind and (text is None or t.text == text)

    def _is_op(self, *texts: str) -> bool:
        return self.tok.kind == "op" and self.tok.text in texts

    def _expect_op(self, text: str) -> _Tok:
        if not self._is_op(text):
            self._error(f"expected {text!r}")
        return self._advance()

    def _error(self, message: str):
        t = self.tok
        got = {"sep": "end of statement", "eof": "end of script"}.get(
            t.kind, repr(t.text))
        raise MatlabSyntaxError(f"{message}, found {got}", t.line)

    def _skip_seps(self) -> None:
        while self.tok.kind == "sep":
            self.p += 1

    def _end_statement(self) -> tuple[bool, int]:
        """Consume the terminator; return (echo, line)."""
        t = self.tok
        if t.kind == "sep":
            self.p += 1
            return t.text != ";", t.line
        if t.kind in ("eof", "kw"):
            return True, t.line
        self._error("unexpected text after the statement")

    # program and blocks -----------------------------------------------

    def program(self) -> list[_Stmt]:
        body = self._block(stop=set())
        if not self._is("eof"):
            self._error("unexpected keyword")
        return body

    def _block(self, stop: set[str]) -> list[_Stmt]:
        body: list[_Stmt] = []
        while True:
            self._skip_seps()
            t = self.tok
            if t.kind == "eof":
                return body
            if t.kind == "kw" and t.text in stop:
                return body
            if t.kind == "kw" and t.text in _BLOCK_END:
                self._error("'end' with no block to close")
            body.append(self._statement())

    def _close_block(self, what: str, line: int) -> int:
        if self.tok.kind == "kw" and self.tok.text in _BLOCK_END:
            end = self._advance().line
            if self.tok.kind == "sep":
                self.p += 1
            return end
        raise MatlabSyntaxError(f"'{what}' opened here is never closed with "
                                f"'end'", line)

    # statements -------------------------------------------------------

    def _statement(self) -> _Stmt:
        t = self.tok
        if t.kind == "kw":
            handler = {
                "if": self._if, "for": self._for, "parfor": self._for,
                "while": self._while, "switch": self._switch,
                "try": self._try, "function": self._function,
                "classdef": self._classdef,
            }.get(t.text)
            if handler:
                return handler()
            if t.text in ("break", "continue", "return"):
                self._advance()
                _, line = self._end_statement()
                return _Simple(t.line, end_line=t.line, word=t.text)
            if t.text in ("global", "persistent"):
                self._advance()
                names = []
                while self._is("id"):
                    names.append(self._advance().text)
                    if self._is_op(","):
                        self._advance()
                if not self._is("sep") and not self._is("eof"):
                    self._error(f"'{t.text}' takes variable names only")
                self._end_statement()
                return _Declare(t.line, end_line=t.line, word=t.text,
                                names=names)
            self._error(f"'{t.text}' is not valid here")
        return self._simple_statement()

    def _simple_statement(self) -> _Stmt:
        line = self.tok.line
        # [a, b] = f(...)
        if self._is_op("["):
            save = self.p
            targets = self._try_multi_targets()
            if targets is not None:
                value = self._expr()
                echo, end = self._end_statement()
                return _Assign(line, end_line=end, targets=targets,
                               value=value, echo=echo, multi=True)
            self.p = save
        # x = ..., x(i) = ..., s.f = ...
        if self._is("id"):
            save = self.p
            try:
                target = self._postfix(lvalue=True)
            except MatlabSyntaxError:
                target = None
            if target is not None and self._is_op("=") and _is_lvalue(target):
                self._advance()
                value = self._expr()
                echo, end = self._end_statement()
                return _Assign(line, end_line=end, targets=[target],
                               value=value, echo=echo)
            self.p = save
        expr = self._expr()
        if self._is_op("="):
            self._error("cannot assign to this expression")
        echo, end = self._end_statement()
        return _ExprStmt(line, end_line=end, expr=expr, echo=echo)

    def _try_multi_targets(self) -> list[_Node] | None:
        """``[a, ~, c] =`` — or None if this bracket is a matrix after all."""
        self._advance()                       # [
        targets: list[_Node] = []
        while not self._is_op("]"):
            if self._is_op(","):
                self._advance()
                continue
            if self._is_op("~"):
                targets.append(_Name(self.tok.line, "~"))
                self._advance()
                continue
            if not self._is("id"):
                return None
            try:
                target = self._postfix(lvalue=True)
            except MatlabSyntaxError:
                return None
            if not _is_lvalue(target):
                return None
            targets.append(target)
        self._advance()                       # ]
        if not self._is_op("="):
            return None
        self._advance()
        return targets

    def _if(self) -> _If:
        start = self._advance().line
        node = _If(start)
        cond = self._expr()
        body = self._block({"elseif", "else"} | _BLOCK_END)
        node.branches.append((cond, body))
        while self._is("kw", "elseif"):
            self._advance()
            cond = self._expr()
            node.branches.append(
                (cond, self._block({"elseif", "else"} | _BLOCK_END)))
        if self._is("kw", "else"):
            self._advance()
            node.orelse = self._block(_BLOCK_END)
        node.end_line = self._close_block("if", start)
        return node

    def _for(self) -> _For:
        start = self._advance().line
        paren = self._is_op("(")
        if paren:
            self._advance()
        if not self._is("id"):
            self._error("expected a loop variable")
        var = self._advance().text
        self._expect_op("=")
        iterable = self._expr()
        if paren:
            self._expect_op(")")
        body = self._block(_BLOCK_END)
        node = _For(start, var=var, iterable=iterable, body=body)
        node.end_line = self._close_block("for", start)
        return node

    def _while(self) -> _While:
        start = self._advance().line
        cond = self._expr()
        body = self._block(_BLOCK_END)
        node = _While(start, cond=cond, body=body)
        node.end_line = self._close_block("while", start)
        return node

    def _switch(self) -> _Switch:
        start = self._advance().line
        node = _Switch(start, subject=self._expr())
        self._skip_seps()
        while self._is("kw", "case"):
            self._advance()
            value = self._expr()
            node.cases.append(
                (value, self._block({"case", "otherwise"} | _BLOCK_END)))
        if self._is("kw", "otherwise"):
            self._advance()
            node.otherwise = self._block(_BLOCK_END)
        node.end_line = self._close_block("switch", start)
        return node

    def _try(self) -> _Try:
        start = self._advance().line
        node = _Try(start, body=self._block({"catch"} | _BLOCK_END))
        if self._is("kw", "catch"):
            catch_line = self._advance().line
            if self._is("id") and self.tok.line == catch_line:
                node.var = self._advance().text
            node.handler = self._block(_BLOCK_END)
        node.end_line = self._close_block("try", start)
        return node

    def _function(self) -> _Function:
        at = self.p
        if at in self._functions:
            node, self.p = self._functions[at]
            return node
        node = self._function_at()
        self._functions[at] = (node, self.p)
        return node

    def _function_at(self) -> _Function:
        start = self._advance().line
        outputs: list[str] = []
        # function [a, b] = name(...)   function a = name(...)   function name
        if self._is_op("["):
            self._advance()
            while not self._is_op("]"):
                if self._is_op(","):
                    self._advance()
                    continue
                if not self._is("id"):
                    self._error("expected an output name")
                outputs.append(self._advance().text)
            self._advance()
            self._expect_op("=")
            name = self._ident("a function name")
        else:
            first = self._ident("a function name")
            if self._is_op("="):
                self._advance()
                outputs = [first]
                name = self._ident("a function name")
            else:
                name = first
        while self._is_op(".") and self._peek().kind == "id":
            self._advance()                    # get.Prop, set.Prop
            name += "." + self._advance().text
        params: list[str] = []
        if self._is_op("("):
            self._advance()
            while not self._is_op(")"):
                if self._is_op(","):
                    self._advance()
                    continue
                if self._is_op("~"):
                    self._advance()
                    params.append(f"_unused{len(params)}")
                    continue
                params.append(self._ident("a parameter name"))
            self._advance()
        arguments = self._arguments_blocks()
        body: list[_Stmt] = []
        nested: list[_Function] = []
        while True:
            body.extend(self._block({"function"} | _BLOCK_END))
            if not self._is("kw", "function"):
                break
            # A function met before this one's own 'end' is nested in it
            # if it is closed with 'end' too; otherwise the file is the
            # kind where every function runs to the next 'function'.
            here = self.p
            try:
                child = self._function()
            except MatlabSyntaxError:
                child = None
            if child is None or not child.closed:
                self.p = here
                break
            nested.append(child)
        node = _Function(start, name=name, params=params, outputs=outputs,
                         body=body, nested=nested, arguments=arguments)
        if self.tok.kind == "kw" and self.tok.text in _BLOCK_END:
            node.end_line = self._close_block("function", start)
            node.closed = True
        else:      # file-terminated function: runs to the next 'function'
            node.end_line = self.toks[self.p - 1].line
        return node

    def _arguments_blocks(self) -> list[_Argument]:
        """The ``arguments … end`` blocks a function may open with."""
        found: list[_Argument] = []
        while True:
            save = self.p
            self._skip_seps()
            if not (self._is("id", "arguments")
                    and (self._peek().kind == "sep"
                         or self._peek().text == "(")):
                self.p = save
                return found
            start = self._advance().line
            words = set()
            if self._is_op("("):
                words = {w.lower() for w in self._attrs()}
            block = []
            while True:
                self._skip_seps()
                if self._is("kw") and self.tok.text in _BLOCK_END:
                    break
                if self._is_op("~", "!"):       # an input left unnamed
                    self._advance()
                    self._end_statement()
                    continue
                if not self._is("id"):
                    self._error("expected an argument's name")
                block.append(self._argument("repeating" in words))
            self._close_block("arguments", start)
            if "output" not in words:
                found.extend(block)

    def _argument(self, repeating: bool) -> _Argument:
        """``name(1,:) class {validators} = default``."""
        arg = _Argument(self.tok.line, name=self._advance().text,
                        repeating=repeating)
        if self._is_op("."):
            self._advance()
            if self._is_op("?"):
                self._advance()
                self._dotted("a class name")
                arg.key = "?"
            else:
                arg.key = self._ident("an argument's name")
        if self._is_op("("):
            self._advance()
            arg.dims = []
            while not self._is_op(")"):
                if self._is_op(","):
                    self._advance()
                elif self._is_op(":"):
                    self._advance()
                    arg.dims.append(None)
                elif self._is("num"):
                    arg.dims.append(int(float(self._advance().text)))
                else:
                    self._error("expected a size such as (1,:)")
            self._advance()
        if self._is("id"):
            arg.cls = self._dotted("a class name")
        if self._is_op("{"):
            self._advance()
            arg.validators = self._args("}")
        if self._is_op("="):
            self._advance()
            arg.default = self._expr()
        if not self._is("eof"):
            self._end_statement()
        return arg

    def _ident(self, what: str) -> str:
        if not self._is("id"):
            self._error(f"expected {what}")
        return self._advance().text

    # classdef ---------------------------------------------------------

    def _dotted(self, what: str) -> str:
        name = self._ident(what)
        while self._is_op(".") and self._peek().kind == "id":
            self._advance()
            name += "." + self._advance().text
        return name

    def _attrs(self) -> dict:
        """``(Access = private, Static)`` — attribute names and their values."""
        attrs: dict = {}
        self._expect_op("(")
        while not self._is_op(")"):
            if self._is_op(","):
                self._advance()
                continue
            negate = False
            if self._is_op("~", "!"):
                self._advance()
                negate = True
            name = self._ident("an attribute name")
            value: object = not negate
            if self._is_op("="):
                self._advance()
                value = self._attr_value()
            attrs[name] = value
        self._advance()
        return attrs

    def _attr_value(self):
        """An attribute's value: a word, true/false, or a list of classes."""
        if self._is_op("{"):
            self._advance()
            names = []
            while not self._is_op("}"):
                if self._is_op(",", "?"):
                    self._advance()
                    continue
                names.append(self._dotted("a class name"))
            self._advance()
            return names
        if self._is_op("?"):
            self._advance()
            return [self._dotted("a class name")]
        if self._is_op("~", "!"):
            self._advance()
            return not self._attr_value()
        if self._is("num"):
            return self._advance().text != "0"
        word = self._dotted("an attribute value")
        return {"true": True, "false": False}.get(word, word)

    def _classdef(self) -> _ClassDef:
        start = self._advance().line
        attrs = self._attrs() if self._is_op("(") else {}
        node = _ClassDef(start, name=self._ident("a class name"), attrs=attrs)
        if self._is_op("<"):
            self._advance()
            node.supers.append(self._dotted("a superclass name"))
            while self._is_op("&"):
                self._advance()
                node.supers.append(self._dotted("a superclass name"))
        while True:
            self._skip_seps()
            t = self.tok
            if t.kind == "kw" and t.text in _BLOCK_END:
                break
            if t.kind == "id" and t.text in ("properties", "methods",
                                             "events", "enumeration"):
                self._advance()
                block_attrs = self._attrs() if self._is_op("(") else {}
                getattr(self, "_class_" + t.text)(node, block_attrs)
                continue
            self._error("expected 'properties', 'methods', 'events', "
                        "'enumeration' or 'end' in a class definition")
        node.end_line = self._close_block("classdef", start)
        return node

    def _class_properties(self, node: _ClassDef, attrs: dict) -> None:
        decls = []
        while True:
            self._skip_seps()
            if self._is("kw") and self.tok.text in _BLOCK_END:
                break
            if not self._is("id"):
                self._error("expected a property name")
            line = self.tok.line
            name = self._advance().text
            depth = 0
            # Size, class and validators come before any default: skip them.
            while not (depth == 0 and (self._is_op("=") or self._is("sep")
                                       or self._is("eof"))):
                if self._is_op("(", "[", "{"):
                    depth += 1
                elif self._is_op(")", "]", "}"):
                    depth -= 1
                self._advance()
            default = None
            if self._is_op("="):
                self._advance()
                default = self._expr()
            decls.append((name, default, line))
            if not self._is("eof"):
                self._end_statement()
        self._close_block("properties", node.line)
        node.props.append((attrs, decls))

    def _class_methods(self, node: _ClassDef, attrs: dict) -> None:
        funcs = []
        while True:
            self._skip_seps()
            if self._is("kw", "function"):
                funcs.append(self._function())
            elif self._is("kw") and self.tok.text in _BLOCK_END:
                break
            elif self._is("eof"):
                self._error("'methods' is never closed with 'end'")
            else:                    # a signature with no body (abstract)
                while not self._is("sep") and not self._is("eof"):
                    self._advance()
        self._close_block("methods", node.line)
        node.methods.append((attrs, funcs))

    def _class_events(self, node: _ClassDef, attrs: dict) -> None:
        while True:
            self._skip_seps()
            if self._is("kw") and self.tok.text in _BLOCK_END:
                break
            node.events.append(self._ident("an event name"))
        self._close_block("events", node.line)

    def _class_enumeration(self, node: _ClassDef, attrs: dict) -> None:
        while True:
            self._skip_seps()
            if self._is("kw") and self.tok.text in _BLOCK_END:
                break
            name = self._ident("an enumeration member name")
            args: list[_Node] = []
            if self._is_op("("):
                self._advance()
                args = self._args(")")
            node.enums.append((name, args))
        self._close_block("enumeration", node.line)

    # expressions — lowest precedence first ----------------------------

    def _expr(self) -> _Node:
        return self._oror()

    def _binary_level(self, ops: tuple[str, ...], nxt) -> _Node:
        left = nxt()
        while self._is_op(*ops):
            t = self._advance()
            left = _Bin(t.line, t.text, left, nxt())
        return left

    def _oror(self):
        return self._binary_level(("||",), self._andand)

    def _andand(self):
        return self._binary_level(("&&",), self._or)

    def _or(self):
        return self._binary_level(("|",), self._and)

    def _and(self):
        return self._binary_level(("&",), self._compare)

    def _compare(self):
        return self._binary_level(("==", "~=", "!=", "<", "<=", ">", ">="),
                                  self._range)

    def _range(self) -> _Node:
        if self._is_op(":") and self._index_context():
            t = self._advance()
            return _Colon(t.line)
        start = self._additive()
        if not self._is_op(":"):
            return start
        line = self._advance().line
        second = self._additive()
        if self._is_op(":"):
            self._advance()
            return _Range(line, start, second, self._additive())
        return _Range(line, start, None, second)

    def _index_context(self) -> bool:
        """A lone ':' is 'all of this dimension' when an argument is just it."""
        nxt = self._peek()
        return nxt.kind == "op" and nxt.text in (",", ")", "}")

    def _additive(self):
        return self._binary_level(("+", "-"), self._multiplicative)

    def _multiplicative(self):
        return self._binary_level(("*", "/", "\\", ".*", "./", ".\\"),
                                  self._unary)

    def _unary(self) -> _Node:
        if self._is_op("-", "+", "~", "!"):
            t = self._advance()
            op = "~" if t.text == "!" else t.text
            return _Unary(t.line, op, self._unary())
        return self._power()

    def _power(self) -> _Node:
        base = self._postfix()
        while self._is_op("^", ".^"):
            t = self._advance()
            # 2^-1 is legal: the exponent may carry its own sign.
            if self._is_op("-", "+", "~", "!"):
                u = self._advance()
                exponent = _Unary(u.line, "~" if u.text == "!" else u.text,
                                  self._postfix())
            else:
                exponent = self._postfix()
            base = _Bin(t.line, t.text, base, exponent)
        return base

    def _postfix(self, lvalue: bool = False) -> _Node:
        node = self._primary(lvalue)
        while True:
            t = self.tok
            if t.kind != "op":
                return node
            # In a matrix, "a (1)" is two elements; the lexer has already put
            # a comma there, so any '(' reaching here belongs to the value.
            if t.text == "(":
                self._advance()
                node = _Index(t.line, node, self._args(")"))
            elif t.text == "{":
                self._advance()
                node = _CellIndex(t.line, node, self._args("}"))
            elif t.text == "." and self._peek().kind == "id":
                self._advance()
                node = _Field(t.line, node, self._advance().text)
            elif t.text == "." and self._peek().kind == "op" \
                    and self._peek().text == "(":
                self._advance()
                self._advance()
                name = self._expr()
                self._expect_op(")")
                node = _Field(t.line, node, name)
            elif t.text in ("'", ".'") and not lvalue:
                self._advance()
                node = _Postfix(t.line, t.text, node)
            else:
                return node

    def _args(self, close: str) -> list[_Node]:
        args: list[_Node] = []
        while not self._is_op(close):
            if self._is_op(","):
                self._advance()
                continue
            if self._is_op(":") and self._peek().kind == "op" \
                    and self._peek().text in (",", close):
                args.append(_Colon(self._advance().line))
                continue
            if close == ")" and self.tok.kind == "id" \
                    and self._peek().kind == "op" \
                    and self._peek().text == "=":
                # ``plot(x, y, LineWidth=2)`` is ``…, 'LineWidth', 2)``.
                name = self._advance()
                self._advance()
                args.append(_Str(name.line, name.text))
            args.append(self._expr())
            if not self._is_op(",", close):
                self._error(f"expected ',' or {close!r}")
        self._advance()
        return args

    def _primary(self, lvalue: bool = False) -> _Node:
        t = self.tok
        if lvalue and t.kind != "id":
            self._error("expected a variable name")
        if t.kind == "num":
            self._advance()
            return _Num(t.line, t.text)
        if t.kind == "str":
            self._advance()
            return _Str(t.line, t.text, t.dq)
        if t.kind == "id":
            self._advance()
            if self._is_op("@") and not self.tok.space_before \
                    and self._peek().kind == "id":
                self._advance()
                return _SuperRef(t.line, t.text, self._dotted("a class name"))
            return _Name(t.line, t.text)
        if t.kind == "kw" and t.text == "end":
            self._advance()
            return _End(t.line)
        if t.kind == "op":
            if t.text == "(":
                self._advance()
                inner = self._expr()
                self._expect_op(")")
                return inner
            if t.text in ("[", "{"):
                return self._matrix()
            if t.text == "@":
                return self._handle()
            if t.text == ":":
                self._advance()
                return _Colon(t.line)
        self._error("expected a value")

    def _matrix(self) -> _Matrix:
        open_tok = self._advance()
        close = "]" if open_tok.text == "[" else "}"
        rows: list[list[_Node]] = [[]]
        while not self._is_op(close):
            if self._is_op(";"):
                self._advance()
                rows.append([])
                continue
            if self._is_op(","):
                self._advance()
                continue
            rows[-1].append(self._expr())
        self._advance()
        rows = [r for r in rows if r]
        return _Matrix(open_tok.line, rows, cell=(close == "}"))

    def _handle(self) -> _Node:
        start = self.p
        t = self._advance()                    # @
        if self._is_op("("):
            self._advance()
            params = []
            while not self._is_op(")"):
                if self._is_op(","):
                    self._advance()
                    continue
                params.append(self._ident("a parameter name"))
            self._advance()
            body = self._expr()
            return _Lambda(t.line, params, body,
                           _source_text(self.toks[start:self.p]))
        name = self._ident("a function name after '@'")
        while self._is_op(".") and not self.tok.space_before:
            self._advance()                       # @package.function
            name += "." + self._ident("a name after '.'")
        return _Handle(t.line, name)


def _source_text(tokens: list[_Tok]) -> str:
    """An expression's tokens as text, closed up as MATLAB's func2str does."""
    return "".join(
        ('"' + t.text.replace('"', '""') + '"' if t.dq else
         "'" + t.text.replace("'", "''") + "'") if t.kind == "str"
        else t.text for t in tokens)


def _is_lvalue(node: _Node) -> bool:
    while isinstance(node, (_Index, _CellIndex, _Field)):
        node = node.target
    return isinstance(node, _Name)


# ──────────────────────────────────────────────────────────────
#  Emitter
# ──────────────────────────────────────────────────────────────

_RT = "__ml__"
_PY_RESERVED = set(keyword.kwlist) | {"print", "exec", "eval", "type", "id",
                                      "len", "list", "dict", "str", "int",
                                      "float", "range", "object", "super",
                                      "locals", "globals"}
_PY_RESERVED -= {"if", "else"}       # never reach here as names anyway


def _names_in(node) -> set[str]:
    """Every name an expression mentions, nested lambdas included."""
    found: set[str] = set()
    stack = [node]
    while stack:
        n = stack.pop()
        if isinstance(n, _Name):
            found.add(n.name)
        if isinstance(n, _Node):
            stack.extend(vars(n).values())
        elif isinstance(n, (list, tuple)):
            stack.extend(n)
    return found


def _walk(node):
    """Every syntax node under a node or list of nodes."""
    stack = [node]
    while stack:
        n = stack.pop()
        if isinstance(n, _Node):
            yield n
            stack.extend(vars(n).values())
        elif isinstance(n, (list, tuple)):
            stack.extend(n)


def _py_name(name: str) -> str:
    """A MATLAB name that is a Python keyword or builtin gets a suffix."""
    return f"{name}_" if name in _PY_RESERVED or name == _RT else name


def _is_function_name(name: str) -> bool:
    """Whether the library, or Python itself, has a function of this name."""
    from .matlab_runtime import _Library
    return hasattr(_Library, f"f_{name}") or hasattr(builtins, name)


def _syms_made(s: _Stmt) -> list[tuple[str, str, list | None]] | None:
    """
    The symbols a ``syms a b`` statement makes, as (variable, symbol, size)
    each, and its assumption words last; None when it is not one that can
    be read here. ``syms`` assigns, so a function's own ``t`` is made by it.
    """
    e = getattr(s, "expr", None)
    if not (isinstance(s, _ExprStmt) and isinstance(e, _Index)
            and isinstance(e.target, _Name) and e.target.name == "syms"
            and e.args and all(isinstance(a, _Str) for a in e.args)):
        return None
    words = [a.value.strip() for a in e.args]
    flags = []
    while words and words[-1].lower() in _SYMS_FLAGS:
        flags.insert(0, words.pop().lower())
    dims = None
    made = []
    for word in reversed(words):
        if word.startswith("["):
            dims = [int(n) if n.isdigit() else n
                    for n in word.strip("[]").replace(",", " ").split()]
            # ``syms A [n n] matrix``: n is read when it runs. Without
            # ``matrix`` it would make variables unknown until then.
            if not all(isinstance(n, int) or (
                    n.isidentifier() and "matrix" in flags) for n in dims):
                return None
            continue
        if not word.isidentifier():
            return None
        if dims and "matrix" not in flags:
            rows, cols = (dims * 2)[:2]
            made += [(n, n, None) for row in _element_names(word, rows, cols)
                     for n in row]
        made.append((word, word, dims))
        dims = None
    if not made:
        return None
    return [*reversed(made), ("", " ".join(
        f for f in flags if f not in ("clear", "matrix")), None)]


_SYMS_FLAGS = ("real", "positive", "integer", "rational", "clear", "matrix")


def _element_names(name: str, rows: int, cols: int) -> list[list[str]]:
    """``A`` of 2×2 is ``A1_1 … A2_2``; a vector's are ``A1 A2 …``."""
    if rows == 1 or cols == 1:
        flat = [f"{name}{k + 1}" for k in range(rows * cols)]
        return [flat] if rows == 1 else [[n] for n in flat]
    return [[f"{name}{i + 1}_{j + 1}" for j in range(cols)]
            for i in range(rows)]


def _assigned_names(body: list[_Stmt], top: bool = False) -> set[str]:
    """Every name a block binds — those are variables, never commands."""
    names: set[str] = set()

    def visit(stmts):
        for s in stmts:
            if isinstance(s, _Assign):
                for t in s.targets:
                    while isinstance(t, (_Index, _CellIndex, _Field)):
                        t = t.target
                    if isinstance(t, _Name) and t.name != "~":
                        names.add(t.name)
            elif isinstance(s, _For):
                names.add(s.var)
                visit(s.body)
            elif isinstance(s, (_While,)):
                visit(s.body)
            elif isinstance(s, _If):
                for _, b in s.branches:
                    visit(b)
                if s.orelse:
                    visit(s.orelse)
            elif isinstance(s, _Switch):
                for _, b in s.cases:
                    visit(b)
                if s.otherwise:
                    visit(s.otherwise)
            elif isinstance(s, _Try):
                visit(s.body)
                visit(s.handler)
                if s.var:
                    names.add(s.var)
            elif isinstance(s, _Declare):
                names.update(s.names)
            elif isinstance(s, _Function) and top:
                names.add(s.name)
            elif isinstance(s, _ExprStmt):
                names.update(n for n, _, _ in _syms_made(s) or () if n)

    visit(body)
    return names


_CLEARS = ("clear", "clearvars")


def _cleared_names(body: list[_Stmt]) -> set[str]:
    """
    The variables a script assigns and may then ``clear``: those are read
    through the runtime, which finds them gone, and not as plain Python
    names, which would fail with ``NameError``. Conservative: a ``clear``
    whose names are not all literal words counts for every variable.
    """
    seen: set[str] = set()
    cleared: set[str] = set()

    def covered(s: _ExprStmt) -> list[str] | None:
        e = s.expr
        if isinstance(e, _Name):
            return None if e.name in _CLEARS else []
        if not (isinstance(e, _Index) and isinstance(e.target, _Name)
                and e.target.name in _CLEARS):
            return []
        words = []
        for a in e.args:
            if not isinstance(a, _Str) or a.value.startswith("-") \
                    or a.value.lower() in ("all", "variables"):
                return None
            words.append(a.value)
        return words or None

    def visit(stmts):
        for s in stmts:
            if isinstance(s, _Function):
                continue
            if isinstance(s, (_For, _While)):
                # A later pass of the loop sees what the body assigns.
                seen.update(_assigned_names(s.body))
            if isinstance(s, _Assign) or _syms_made(s):
                seen.update(_assigned_names([s]))
            elif isinstance(s, _For):
                seen.add(s.var)
            elif isinstance(s, _ExprStmt):
                words = covered(s)
                if words is None:
                    cleared.update(seen)
                else:
                    cleared.update(n for n in seen if any(
                        fnmatch.fnmatchcase(n, w) for w in words))
            if isinstance(s, _Try) and s.var:
                seen.add(s.var)
            blocks = [getattr(s, "body", None), getattr(s, "handler", None),
                      getattr(s, "orelse", None),
                      getattr(s, "otherwise", None)]
            blocks += [b for _, b in getattr(s, "branches", ())]
            blocks += [b for _, b in getattr(s, "cases", ())]
            for b in blocks:
                if b:
                    visit(b)

    visit(body)
    return cleared


def _declares(body: list[_Stmt], word: str) -> bool:
    """Whether a function body says ``persistent`` (or ``global``) anywhere."""
    for s in body:
        if isinstance(s, _Declare) and s.word == word:
            return True
        blocks = [getattr(s, "body", None), getattr(s, "handler", None),
                  getattr(s, "orelse", None), getattr(s, "otherwise", None)]
        blocks += [b for _, b in getattr(s, "branches", ())]
        blocks += [b for _, b in getattr(s, "cases", ())]
        if not isinstance(s, _Function) and any(
                _declares(b, word) for b in blocks if b):
            return True
    return False


class _Emitter:
    def __init__(self, variables: set[str],
                 cleared: frozenset[str] = frozenset()) -> None:
        #: Names a ``clear`` may remove after they are assigned: they are
        #: always read through the runtime (see :func:`_cleared_names`).
        self.cleared = cleared
        self.vars = set(variables) - cleared
        self.lines: list[tuple[int, str, int]] = []   # indent, text, mline
        self._switch_count = 0
        self._outputs: list[str] | None = None        # inside a function
        self._fname = ""                              # ... named this
        #: The class whose method is being translated, for ``name@Super``.
        self.klass: str | None = None
        #: Names declared ``global`` or ``persistent``: read from, and
        #: written back to, the store that outlives this call.
        self.linked: dict[str, str] = {}
        #: Inside a function, the variables a ``clear`` may delete.
        self._own: set[str] | None = None
        #: Names written into (``x(k) = v``, ``x.f = v``, ``[x{:}] = …``),
        #: not merely rebound: such a name must not still be the caller's.
        self._written: set[str] = set()
        #: Functions of this file that no variable here hides: naming one
        #: alone (``x = f``, or ``f`` as a statement) calls it.
        self.functions: frozenset[str] = frozenset()
        #: Inside an anonymous function: the name of the dict holding the
        #: workspace variables it captured, and the names it captured.
        self.cap: str | None = None
        self.captured: frozenset[str] = frozenset()

    def _bind(self, name: str) -> None:
        if name not in self.cleared:
            self.vars.add(name)

    def code(self) -> str:
        return "\n".join("    " * i + t for i, t, _ in self.lines) + "\n"

    def line_map(self) -> list[int]:
        return [m for _, _, m in self.lines]

    def _put(self, indent: int, text: str, line: int) -> None:
        self.lines.append((indent, text, line))

    def _block(self, stmts: list[_Stmt], indent: int, line: int) -> None:
        if not stmts:
            self._put(indent, "pass", line)
        for s in stmts:
            self.statement(s, indent)

    # statements -------------------------------------------------------

    def statement(self, s: _Stmt, i: int) -> None:
        if isinstance(s, _Assign):
            self._assign(s, i)
        elif isinstance(s, _ExprStmt):
            self._expr_stmt(s, i)
        elif isinstance(s, _If):
            for n, (cond, body) in enumerate(s.branches):
                word = "if" if n == 0 else "elif"
                self._put(i, f"{word} {_RT}.truth({self.expr(cond)}):",
                          cond.line)
                self._block(body, i + 1, cond.line)
            if s.orelse is not None:
                self._put(i, "else:", s.line)
                self._block(s.orelse, i + 1, s.line)
        elif isinstance(s, _For):
            var = _py_name(s.var)
            self._switch_count += 1
            cols = f"_for{self._switch_count}"
            self._put(i, f"{cols} = {_RT}.iterate("
                         f"{self.expr(s.iterable)})", s.line)
            # A loop over nothing still leaves the variable behind, empty.
            self._put(i, f"if not {cols}:", s.line)
            self._put(i + 1, f"{var} = {_RT}.empty_loop_var()", s.line)
            self._write_back(s.var, i + 1, s.line)
            self._put(i, f"for {var} in {cols}:", s.line)
            # A global or persistent loop variable is written each time
            # round, as an assignment to it would be.
            self._write_back(s.var, i + 1, s.line)
            self._block(s.body, i + 1, s.line)
        elif isinstance(s, _While):
            self._put(i, f"while {_RT}.truth({self.expr(s.cond)}):", s.line)
            self._block(s.body, i + 1, s.line)
        elif isinstance(s, _Switch):
            self._switch_count += 1
            subject = f"_switch{self._switch_count}"
            self._put(i, f"{subject} = {self.expr(s.subject)}", s.line)
            for n, (value, body) in enumerate(s.cases):
                word = "if" if n == 0 else "elif"
                self._put(i, f"{word} {_RT}.case_matches({subject}, "
                             f"{self.expr(value)}):", value.line)
                self._block(body, i + 1, value.line)
            if s.otherwise is not None:
                if s.cases:
                    self._put(i, "else:", s.line)
                    self._block(s.otherwise, i + 1, s.line)
                else:
                    self._block(s.otherwise, i, s.line)
        elif isinstance(s, _Try):
            self._put(i, "try:", s.line)
            self._block(s.body, i + 1, s.line)
            # Python unbinds ``as`` names when the handler ends; MATLAB keeps
            # the identifier, so it is assigned from a throwaway name.
            self._put(i, "except Exception as _err:", s.line)
            if s.var:
                name = _py_name(s.var)
                self._put(i + 1, f"{name} = {_RT}.MException.wrap(_err)",
                          s.line)
                self._write_back(s.var, i + 1, s.line)
            self._block(s.handler, i + 1, s.line)
        elif isinstance(s, _Declare):
            self._declare(s, i)
        elif isinstance(s, _Simple):
            if s.word == "return":
                self._put(i, self._return_text(), s.line)
            else:
                self._put(i, s.word, s.line)
        elif isinstance(s, _Function):
            self._function(s, i)
        elif isinstance(s, _ClassDef):
            self._classdef(s, i)
        else:                                            # pragma: no cover
            raise MatlabSyntaxError("unsupported statement", s.line)

    def _return_text(self) -> str:
        if self._outputs is None:
            return f"raise {_RT}.ScriptReturn()"
        if not self._outputs:
            return "return None"
        if self._outputs[-1] == "varargout":
            # varargout's elements are the outputs after the named ones.
            names = "".join(f"{_py_name(o)}, " for o in self._outputs[:-1])
            return (f"return {_RT}.outputs_var(({names}), varargout, "
                    f"nargout, {self._shown_name()!r}, "
                    f"{tuple(self._outputs[:-1])!r})")
        names = ", ".join(_py_name(o) for o in self._outputs)
        return (f"return {_RT}.outputs(({names},), nargout, "
                f"{tuple(self._outputs)!r}, {self._shown_name()!r})")

    def _shown_name(self) -> str:
        """The function's name as MATLAB's messages give it: a class
        method's is ``Class/method``."""
        if self.klass and self._fname.startswith(f"{self.klass}__"):
            return f"{self.klass}/{self._fname[len(self.klass) + 2:]}"
        return self._fname

    def _function(self, f: _Function, i: int,
                  shared: frozenset[str] = frozenset(),
                  outer: frozenset[str] = frozenset()) -> None:
        mine = (_assigned_names(f.body) | set(f.params) | set(f.outputs)
                | {c.name for c in f.nested})
        inner = _Emitter(mine | {f.name} | set(outer),
                         frozenset(_cleared_names(f.body)))
        #: What a ``clear`` in the body may delete: the function's own
        #: variables (not its nested functions).
        inner._own = mine - {c.name for c in f.nested}
        nested = {c.name for c in f.nested}
        inner.functions = (self.functions - mine) | nested | (
            {f.name} - mine)
        inner._outputs = f.outputs
        inner._fname = f.name
        inner.klass = self.klass
        params = [p for p in f.params if p != "varargin"]
        sig = [f"{_py_name(p)}=None" for p in params]
        if f.arguments:
            sig = ["*_given"]
        elif "varargin" in f.params:
            sig.append("*varargin")
        else:
            sig.append("*_extra")      # caught below: too many inputs
        sig.append("nargout=1")
        if f.ctor:
            sig.append("_self=None")
        if _declares(f.body, "persistent"):
            # A default dict lives as long as the function: that is
            # exactly a persistent variable's lifetime.
            sig.append("_persist={}")
        outs = "(" + "".join(repr(o) + ", " for o in f.outputs) + ")"
        if f.arguments:             # what ``nargin('f')`` answers
            groups = {a.name for a in f.arguments if a.key}
            n = len([p for p in params if p not in groups])
            open_ended = "varargin" in f.params or any(
                a.repeating for a in f.arguments)
            outs += f", {-(n + 1) if open_ended else n}"
        self._put(i, f"@{_RT}.function_with({outs})", f.line)
        self._put(i, f"def {_py_name(f.name)}({', '.join(sig)}):", f.line)
        body_indent = i + 1
        if shared:
            # The parent's variables, written through to the parent.
            self._put(body_indent, "nonlocal " + ", ".join(
                _py_name(n) for n in sorted(shared)), f.line)
        if f.arguments:
            self._bind_arguments(f, inner, body_indent)
        elif "varargin" not in f.params:
            self._put(body_indent, f"if _extra: raise {_RT}.too_many_inputs()",
                      f.line)
        if params and not f.arguments:
            count = " + ".join(f"({_py_name(p)} is not None)" for p in params)
            self._put(body_indent, f"nargin = int({count})", f.line)
        if "varargin" in f.params and not f.arguments:
            self._put(body_indent, f"varargin = {_RT}.varargs(varargin)",
                      f.line)
            if params:
                self._put(body_indent, "nargin += len(varargin)", f.line)
            else:
                self._put(body_indent, "nargin = len(varargin)", f.line)
        share_at = len(self.lines)
        for out in f.outputs:
            if out not in f.params:
                start = "_self" if f.ctor and out == f.outputs[0] else "None"
                self._put(body_indent, f"{_py_name(out)} = {start}", f.line)
        for child in f.nested:
            # Defined up front, so the body may call it from any line.
            written = (_assigned_names(child.body) & mine
                       ) - set(child.params) - set(child.outputs)
            inner._function(child, body_indent, frozenset(written),
                            frozenset(mine | outer))
        for stmt in f.body:
            inner.statement(stmt, body_indent)
        # The caller still holds what it passed, so a parameter the body
        # writes into is marked shared at entry and the first write copies
        # it. One the body only reads (or rebinds) needs no mark: whatever
        # would keep it (a store, a container, a capture) marks it itself,
        # and the caller's own writes after the call stay in place. Nested
        # functions share the scope, and a name declared global or
        # persistent is kept elsewhere: those keep the mark.
        keep = [p for p in f.params
                if f.nested or p in inner._written or p in inner.linked]
        if keep:
            self.lines.insert(share_at, (body_indent, f"{_RT}.share("
                              + "".join(f"{_py_name(p)}, " for p in keep)
                              + ")", f.line))
        if not f.body:
            inner._put(body_indent, "pass", f.line)
        inner._put(body_indent, inner._return_text(), f.end_line or f.line)
        self.lines.extend(inner.lines)
        self._bind(f.name)

    def _bind_arguments(self, f: _Function, inner: _Emitter,
                        i: int) -> None:
        """
        A function with ``arguments`` blocks: its inputs handed out to the
        positional, repeating and name-value arguments declared, then each
        given its default, its size and class, and its validators.
        """
        named: dict[str, list[str]] = {}
        for a in f.arguments:
            if a.key:
                named.setdefault(a.name, []).append(a.key)
        repeating = [a.name for a in f.arguments if a.repeating]
        plain = [p for p in f.params
                 if p not in named and p not in repeating and p != "varargin"]
        defaults = {a.name for a in f.arguments
                    if not a.key and a.default is not None}
        declared = {a.name for a in f.arguments}
        needed = 0
        for k, p in enumerate(plain):
            if (p in declared or p.startswith("_unused")) \
                    and p not in defaults:
                needed = k + 1
        rest = repeating or (["varargin"] if "varargin" in f.params else [])
        names = [*plain, *rest, *named]
        self._put(i, "".join(f"{_py_name(n)}, " for n in names)
                  + f"nargin = {_RT}.bind_arguments(_given, {len(plain)}, "
                    f"{needed}, {rest!r}, {named!r})", f.line)
        for a in f.arguments:
            var = _py_name(a.name)
            if a.repeating:
                continue
            where = (f"name-value argument '{a.key}'" if a.key else
                     f"argument at position {f.params.index(a.name) + 1}"
                     if a.name in f.params else f"argument '{a.name}'")
            if a.key == "?":
                continue
            value = f"{var}[{a.key!r}]" if a.key else var
            missing = (f"{a.key!r} not in {var}" if a.key
                       else f"{var} is None")
            if a.default is not None:
                self._put(i, f"if {missing}:", a.line)
                self._put(i + 1, f"{value} = {inner.expr(a.default)}",
                          a.line)
            if a.dims is None and not a.cls and not a.validators:
                continue
            self._put(i, f"if not ({missing}):", a.line)
            if a.dims is not None or a.cls:
                dims = None if a.dims is None else tuple(a.dims)
                self._put(i + 1, f"{value} = {_RT}.convert_argument({value}, "
                                 f"{dims!r}, {a.cls!r}, {where!r})", a.line)
            for v in a.validators:
                if isinstance(v, _Name):
                    subject = _Name(a.line, a.name)
                    if a.key:
                        subject = _Field(a.line, subject, a.key)
                    v = _Index(a.line, v, [subject])
                self._put(i + 1, f"{_RT}.validate_argument(lambda: "
                                 f"{inner.expr(v, nargout=0)}, {where!r})",
                          a.line)
            if len(self.lines) and self.lines[-1][1].startswith("if not ("):
                self._put(i + 1, "pass", a.line)     # pragma: no cover

    def _classdef(self, c: _ClassDef, i: int) -> None:
        """The class's methods as functions, then one call that builds it."""
        methods = []
        for attrs, funcs in c.methods:
            for f in funcs:
                kind = ("ctor" if f.name == c.name
                        else f.name.split(".")[0] if f.name[:4] in
                        ("get.", "set.") else "method")
                py = f"{c.name}__{f.name.replace('.', '_')}"
                clone = _Function(f.line, end_line=f.end_line, name=py,
                                  params=f.params, outputs=f.outputs,
                                  body=f.body, ctor=kind == "ctor",
                                  arguments=f.arguments)
                self.klass = c.name
                self._function(clone, i)
                explicit = sorted({n.superclass for n in _walk(f.body)
                                   if isinstance(n, _SuperRef)})
                methods.append(f"({f.name!r}, {py}, {kind!r}, {attrs!r}, "
                               f"{explicit!r})")
        props = []
        for attrs, decls in c.props:
            for name, default, _line in decls:
                fn = "None"
                if default is not None:
                    inner = _Emitter(set())
                    inner.klass = c.name
                    fn = f"lambda: {inner.expr(default)}"
                props.append(f"({name!r}, {fn}, {attrs!r})")
        enums = []
        for name, args in c.enums:
            inner = _Emitter(set())
            inner.klass = c.name
            enums.append(f"({name!r}, lambda: ({inner._arglist(args)}))")
        self._put(i, f"__ml_class__ = {_RT}.make_class({c.name!r}, "
                     f"{c.supers!r}, {c.attrs!r}, [{', '.join(props)}], "
                     f"[{', '.join(methods)}], [{', '.join(enums)}], "
                     f"{c.events!r})", c.line)

    def _assign(self, s: _Assign, i: int) -> None:
        if (s.multi and len(s.targets) == 1
                and isinstance(s.targets[0], _CellIndex)
                and isinstance(s.targets[0].target, _Name)):
            self._assign_list(s, i)
            return
        if s.multi and len(s.targets) == 1 and self._is_field_list(
                s.targets[0]):
            self._assign_field_list(s, i)
            return
        if s.multi and any(self._is_list_target(t) for t in s.targets):
            self._assign_mixed(s, i)
            return
        single = (s.multi and len(s.targets) == 1
                  and not (isinstance(s.targets[0], _Name)
                           and s.targets[0].name == "~"))
        if s.multi and not single:      # ``[a] = f(x)`` is plain ``a = f(x)``
            n = len(s.targets)
            value = self.expr(s.value, nargout=n)
            temps = [f"_out{k}" for k in range(n)]
            self._put(i, f"{', '.join(temps)} = {_RT}.unpack({value}, {n})",
                      s.line)
            for target, temp in zip(s.targets, temps, strict=False):
                if isinstance(target, _Name) and target.name == "~":
                    continue
                self._store(target, temp, i, s.line)
                if s.echo:
                    self._echo(target, i, s.line)
            return
        target = s.targets[0]
        value = self.expr(s.value, nargout=1)
        if isinstance(s.value, (_Field, _CellIndex)):
            # ``x = s.a`` / ``x = c{:}``: a comma-separated list gives its
            # first value, and none at all is an error.
            value = f"{_RT}.first_of_list({value})"
        self._store(target, value, i, s.line)
        if s.echo:
            self._echo(target, i, s.line)

    @staticmethod
    def _is_field_list(t: _Node) -> bool:
        """``s.f`` or ``s(idx).f`` of a plain variable ``s``: as the only
        target in brackets it names one field of every element."""
        if not isinstance(t, _Field) or not isinstance(t.name, str):
            return False
        inner = t.target
        if isinstance(inner, _Index):
            inner = inner.target
        return isinstance(inner, _Name)

    def _assign_field_list(self, s: _Assign, i: int) -> None:
        """``[s.f] = deal(...)`` and ``[s(1:2).f] = ...``: one output for
        each element named, stored in its field ``f``."""
        target = s.targets[0]
        inner = target.target
        args = "None"
        if isinstance(inner, _Index):
            args = f"({self._arglist(inner.args)})"
            inner = inner.target
        name = inner.name
        current = (self._linked_read(name) if name in self.linked
                   else f"{_RT}.existing({name!r}, locals())")
        self._put(i, f"_csn = {_RT}.field_count({current}, {args})", s.line)
        value = self.expr(s.value, nargout="_csn")
        self._bind(name)
        self._written.add(name)
        self._put(i, f"{_py_name(name)} = {_RT}.field_store({current}, "
                     f"{args}, {target.name!r}, {value}, _csn)", s.line)
        self._write_back(name, i, s.line)
        if s.echo:
            self._echo(target, i, s.line)

    @staticmethod
    def _is_list_target(t: _Node) -> bool:
        return isinstance(t, _CellIndex) and isinstance(t.target, _Name)

    def _assign_mixed(self, s: _Assign, i: int) -> None:
        """``[a, c{:}] = f(...)``: a list target takes as many outputs as it
        names, so the call's nargout is only known when this runs."""
        counts = []
        for t in s.targets:
            if not self._is_list_target(t):
                counts.append("1")
                continue
            name = t.target.name
            current = (self._linked_read(name) if name in self.linked
                       else f"{_RT}.existing({name!r}, locals())")
            counts.append(f"{_RT}.list_count({current}, "
                          f"({self._arglist(t.args)}))")
        self._put(i, f"_csc = [{', '.join(counts)}]", s.line)
        self._put(i, "_csn = sum(_csc)", s.line)
        value = self.expr(s.value, nargout="_csn")
        self._put(i, f"_cso = {_RT}.unpack({value}, _csn)", s.line)
        self._put(i, "_csp = 0", s.line)
        for k, t in enumerate(s.targets):
            if self._is_list_target(t):
                name = t.target.name
                current = (self._linked_read(name) if name in self.linked
                           else f"{_RT}.existing({name!r}, locals())")
                self._bind(name)
                self._written.add(name)
                self._put(i, f"{_py_name(name)} = {_RT}.list_part("
                             f"{current}, ({self._arglist(t.args)}), "
                             f"_cso, _csp, _csc[{k}])", s.line)
                self._write_back(name, i, s.line)
            elif isinstance(t, _Name) and t.name == "~":
                pass
            else:
                self._store(t, "_cso[_csp]", i, s.line)
            self._put(i, f"_csp += _csc[{k}]", s.line)
            if s.echo and not (isinstance(t, _Name) and t.name == "~"):
                self._echo(t, i, s.line)

    def _assign_list(self, s: _Assign, i: int) -> None:
        """``[c{k}] = f(...)``: as many outputs as ``c{k}`` names."""
        target = s.targets[0]
        name = target.target.name
        current = (self._linked_read(name) if name in self.linked
                   else f"{_RT}.existing({name!r}, locals())")
        args = self._arglist(target.args)
        self._put(i, f"_csn = {_RT}.list_count({current}, ({args}))",
                  s.line)
        value = self.expr(s.value, nargout="_csn")
        self._bind(name)
        self._written.add(name)
        self._put(i, f"{_py_name(name)} = {_RT}.list_store({current}, "
                     f"({args}), {value}, _csn)", s.line)
        self._write_back(name, i, s.line)
        if s.echo:
            self._echo(target, i, s.line)

    def _echo(self, target: _Node, i: int, line: int) -> None:
        base = target
        while isinstance(base, (_Index, _CellIndex, _Field)):
            base = base.target
        self._put(i, f"{_RT}.show({base.name!r}, {_py_name(base.name)})",
                  line)

    def _store(self, target: _Node, value: str, i: int, line: int) -> None:
        if isinstance(target, _Name):
            self._bind(target.name)
            # The right side may be held elsewhere too (another variable, an
            # element of a cell): see the runtime's share().
            self._put(i, f"{_py_name(target.name)} = {_RT}.share({value})",
                      line)
            self._write_back(target.name, i, line)
            return
        path = []
        node = target
        while isinstance(node, (_Index, _CellIndex, _Field)):
            if isinstance(node, _Field):
                key = (repr(node.name) if isinstance(node.name, str)
                       else self.expr(node.name))
                path.append(f"('.', {key})")
            else:
                kind = "()" if isinstance(node, _Index) else "{}"
                path.append(f"({kind!r}, ({self._arglist(node.args)}))")
            node = node.target
        path.reverse()
        name = _py_name(node.name)
        self._written.add(node.name)
        self._bind(node.name)
        current = (self._linked_read(node.name) if node.name in self.linked
                   else f"{_RT}.existing({name!r}, locals())")
        self._put(i, f"{name} = {_RT}.assign({current}, "
                     f"[{', '.join(path)}], {value}, owned=True)", line)
        self._write_back(node.name, i, line)

    def _declare(self, s: _Declare, i: int) -> None:
        if s.word == "persistent" and self._outputs is None:
            raise MatlabSyntaxError("persistent can only be used in a "
                                    "function", s.line)
        for name in s.names:
            self._bind(name)
            self.linked[name] = s.word
            if s.word == "global":
                top = self._outputs is None
                self._put(i, f"{_py_name(name)} = {_RT}.declare_global("
                             f"{name!r}, {top})", s.line)
            else:
                self._put(i, f"{_py_name(name)} = {_RT}.persistent("
                             f"_persist, {name!r})", s.line)

    def _linked_read(self, name: str) -> str:
        if self.linked[name] == "global":
            return f"{_RT}.get_global({name!r})"
        return f"_persist[{name!r}]"

    def _write_back(self, name: str, i: int, line: int) -> None:
        kind = self.linked.get(name)
        if kind == "global":
            self._put(i, f"{_RT}.set_global({name!r}, {_py_name(name)})",
                      line)
        elif kind == "persistent":
            self._put(i, f"_persist[{name!r}] = {_py_name(name)}", line)

    def _clear_in_function(self, s: _ExprStmt, i: int) -> bool:
        """
        ``clear`` in a function deletes the function's own variables, which
        are Python locals: the runtime cannot reach them, and its own
        ``clear`` would empty the base workspace instead.
        """
        e = s.expr
        if isinstance(e, _Name):
            target, args = e.name, []
        elif isinstance(e, _Index) and isinstance(e.target, _Name):
            target, args = e.target.name, e.args
        else:
            return False
        if self._own is None or target not in _CLEARS \
                or target in self.vars:
            return False
        self._switch_count += 1
        pred = f"_clr{self._switch_count}"
        self._put(i, f"{pred} = {_RT}.clear_in_function(("
                     f"{self._arglist(args)}))", s.line)
        for name in sorted(self._own):
            py = _py_name(name)
            self._put(i, f"if {pred}({name!r}):", s.line)
            if self._outputs and name in self._outputs:
                # An output is None until it is assigned.
                self._put(i + 1, f"{py} = None", s.line)
                continue
            self._put(i + 1, "try:", s.line)
            self._put(i + 2, f"del {py}", s.line)
            self._put(i + 1, "except NameError:", s.line)
            self._put(i + 2, "pass", s.line)
        return True

    def _load_in_function(self, s: _ExprStmt, i: int) -> bool:
        """
        ``load`` in a function sets the function's own variables, which are
        Python locals. A name the function never assigns itself is kept in
        ``_loaded``, where the runtime's ``lookup`` finds it.
        """
        e = s.expr
        if isinstance(e, _Name):
            target, args = e.name, []
        elif isinstance(e, _Index) and isinstance(e.target, _Name):
            target, args = e.target.name, e.args
        else:
            return False
        if self._own is None or target != "load" or target in self.vars \
                or target in self.functions:
            return False
        self._switch_count += 1
        new = f"_ld{self._switch_count}"
        self._put(i, f"{new} = {_RT}.load_values(({self._arglist(args)}))",
                  s.line)
        for name in sorted(self._own):
            self._put(i, f"if {name!r} in {new}:", s.line)
            self._store(_Name(s.line, name), f"{new}.pop({name!r})", i + 1,
                        s.line)
        self._put(i, f"_loaded = {{**locals().get('_loaded', {{}}), "
                     f"**{new}}}", s.line)
        return True

    def _expr_stmt(self, s: _ExprStmt, i: int) -> None:
        if self._clear_in_function(s, i) or self._load_in_function(s, i):
            return
        made = None if "syms" in self.vars else _syms_made(s)
        if made:
            *symbols, (_, flags, _) = made
            for name, symbol, dims in symbols:
                dims = dims and "[" + ", ".join(
                    f"int({self._name_ref(n)})" if isinstance(n, str)
                    else str(n) for n in dims) + "]"
                self._store(_Name(s.line, name), f"{_RT}.new_symbol("
                            f"{symbol!r}, {dims}, {flags.split()!r})",
                            i, s.line)
            return
        e = s.expr
        if isinstance(e, _Name) and e.name in self.functions:
            self._put(i, f"{_RT}.statement({self.expr(e, nargout=0)}, "
                         f"{s.echo})", s.line)
            return
        if isinstance(e, _Name) and e.name in self.vars:
            if s.echo:
                self._put(i, f"{_RT}.show({e.name!r}, "
                             f"{self._name_ref(e.name)})", s.line)
            else:
                self._put(i, f"{_py_name(e.name)}", s.line)
            return
        if isinstance(e, _Name):
            # Assigned before this script (at the prompt, say) or a function:
            # only the runtime knows which, and so whether it echoes as
            # ``x = …`` or runs and echoes ``ans = …``.
            self._put(i, f"{_RT}.bare({e.name!r}, globals(), locals(), "
                         f"{s.echo})", s.line)
            return
        if (isinstance(e, _Index) and isinstance(e.target, _Name)
                and e.target.name == "set" and "set" not in self.vars
                and e.args and isinstance(e.args[0], _Name)
                and e.args[0].name in self.vars):
            # ``set(G, ...)`` with no output changes the model G in place.
            held = e.args[0]
            call = self.expr(e, nargout=0)
            self._store(held, f"{_RT}.set_target({self._name_ref(held.name)}"
                              f", {call})", i, s.line)
            return
        if (isinstance(e, _Index) and isinstance(e.target, _Name)
                and e.target.name == "set" and "set" not in self.vars
                and e.args and isinstance(e.args[0], _Name)
                and e.args[0].name not in self.linked):
            # ``set(G, ...)`` where G was made earlier (at the prompt): the
            # runtime rebinds it when the call changed a model.
            self._put(i, f"{_RT}.set_outer({e.args[0].name!r}, globals(), "
                         f"locals(), {self.expr(e, nargout=0)})", s.line)
            return
        self._put(i, f"{_RT}.statement({self.expr(e, nargout=0)}, "
                     f"{s.echo})", s.line)

    # expressions --------------------------------------------------------

    def _arglist(self, args: list[_Node]) -> str:
        parts = [self._arg(a, k, len(args)) for k, a in enumerate(args)]
        return "".join(p + ", " for p in parts)

    def _arg(self, node: _Node, k: int, n: int) -> str:
        if isinstance(node, _Colon):
            return f"{_RT}.COLON"
        return self._spread(node, (k, n))

    def _spread(self, node: _Node, end_dim=None) -> str:
        """
        An element of an argument list or matrix row. ``c{:}`` there is a
        comma-separated list: zero or more values, spliced in place.
        """
        if isinstance(node, _CellIndex):
            target = self.expr(node.target, end_dim=end_dim)
            return (f"*{_RT}.cell_list({target}, "
                    f"({self._arglist(node.args)}))")
        if isinstance(node, _Field) and not self._is_map_class(node):
            # ``s.a`` of a struct array is one value per element.
            return f"*{_RT}.field_list({self.expr(node, end_dim=end_dim)})"
        return self.expr(node, end_dim=end_dim)

    def _name_ref(self, name: str) -> str:
        """A bare name: a variable as is; a function is called with no args."""
        if name in self.functions:
            return f"{_RT}.call({_py_name(name)}, (), nargout=1)"
        if name in self.linked:
            return self._linked_read(name)
        if name in self.captured:
            return f"{_RT}.bound({_py_name(name)}, {name!r})"
        if name in self.vars:
            return _py_name(name)
        if self.cap:
            return f"{_RT}.read({name!r}, globals(), locals(), {self.cap})"
        return f"{_RT}.read({name!r}, globals(), locals())"

    def _callee(self, name: str) -> str:
        if name in self.linked:
            return self._linked_read(name)
        if name in self.captured:
            return f"{_RT}.bound({_py_name(name)}, {name!r})"
        # ``rank = rank(A)``: a variable that shares a function's name is
        # that function until it is assigned.
        if name in self.vars:
            if not _is_function_name(name):
                return _py_name(name)
            return f"{_RT}.own({name!r}, globals(), locals())"
        if name in ("nargin", "nargout"):
            return f"{_RT}.lookup({name!r}, globals(), locals(), call=True)"
        if self.cap:
            return (f"{_RT}.lookup({name!r}, globals(), locals(), "
                    f"cap={self.cap})")
        return f"{_RT}.lookup({name!r}, globals(), locals())"

    def expr(self, node: _Node, nargout: int = 1,
             end_dim: tuple[int, int] | None = None) -> str:
        e = lambda n: self.expr(n, end_dim=end_dim)            # noqa: E731
        if isinstance(node, _Num):
            text = node.text.replace("d", "e").replace("D", "e")
            if text[-1] in "ij":
                return f"{text[:-1]}j"
            if node.big:
                return repr(float(text))    # a literal is a double: 2^53 + 1 rounds
            return text
        if isinstance(node, _Str):
            if node.dq:
                return f"{_RT}.string({node.value!r})"
            return repr(node.value)
        if isinstance(node, _Name):
            if nargout != 1 and (node.name not in self.vars
                                 or node.name in self.functions):
                return (f"{_RT}.call({self._callee(node.name)}, (), "
                        f"nargout={nargout})")
            return self._name_ref(node.name)
        if isinstance(node, _End):
            if end_dim is None:
                raise MatlabSyntaxError("'end' used outside an index",
                                        node.line)
            return f"{_RT}.End({end_dim[0]}, {end_dim[1]})"
        if isinstance(node, _Colon):
            return f"{_RT}.COLON"
        if isinstance(node, _Bin):
            return self._binary(node, e)
        if isinstance(node, _Unary):
            fn = {"-": "uminus", "+": "uplus", "~": "logical_not"}[node.op]
            return f"{_RT}.{fn}({e(node.operand)})"
        if isinstance(node, _Postfix):
            fn = "ctranspose" if node.op == "'" else "transpose"
            return f"{_RT}.{fn}({e(node.operand)})"
        if isinstance(node, _Range):
            step = e(node.step) if node.step is not None else "1"
            return (f"{_RT}.colon({e(node.start)}, {step}, "
                    f"{e(node.stop)})")
        if isinstance(node, _Index):
            target = node.target
            # ``x(round(end/2))``: a call inside an index; if its callee is a
            # function, the ``end`` is the enclosing index's (decided when it
            # runs, as the translator may not know every variable).
            nested = end_dim is not None and isinstance(target, _Name)
            args = self._arglist(node.args)
            if self._is_map_class(target):
                return (f"{_RT}.containers_map(globals(), locals(), "
                        f"({args}))")
            if isinstance(target, _SuperRef):
                held = (_py_name(target.name) if target.name in self.vars
                        else "None")
                return (f"{_RT}.super_call({self.klass!r}, "
                        f"{target.superclass!r}, {target.name!r}, ({args}), "
                        f"nargout={nargout}, obj={held})")
            if isinstance(target, _Field) and isinstance(target.name, str):
                return (f"{_RT}.call({self._field(target, False)}, "
                        f"({args}), nargout={nargout})")
            if isinstance(target, _Name) and target.name in ("int64", "uint64") \
                    and len(node.args) == 1:
                # int64(9007199254740993): the one literal that is no double.
                arg, minus = node.args[0], ""
                if isinstance(arg, _Unary) and arg.op == "-":
                    arg, minus = arg.operand, "-"
                if isinstance(arg, _Num) and arg.big:
                    args = f"{minus}{int(arg.text)}, "
            if isinstance(target, _Name):
                # A plot names its curves after the variables passed, the way
                # MATLAB's legend does, and a table its columns after them —
                # so pass those names along.
                names = ""
                if target.name not in self.vars and any(
                        isinstance(a, _Name) for a in node.args):
                    names = ", names=(" + "".join(
                        f"{a.name!r}, " if isinstance(a, _Name) else "None, "
                        for a in node.args) + ")"
                if nested:
                    names += ", nested=True"
                return (f"{_RT}.call({self._callee(target.name)}, ({args}), "
                        f"nargout={nargout}{names})")
            return f"{_RT}.call({e(target)}, ({args}), nargout={nargout})"
        if isinstance(node, _CellIndex):
            return (f"{_RT}.cell_index({e(node.target)}, "
                    f"({self._arglist(node.args)}))")
        if isinstance(node, _Field):
            if self._is_map_class(node):
                return (f"{_RT}.containers_map(globals(), locals(), (), "
                        f"True)")
            return self._field(node, True)
        if isinstance(node, _Matrix):
            rows = ", ".join("[" + ", ".join(self._spread(x, end_dim)
                                             for x in row) + "]"
                             for row in node.rows)
            fn = "cell" if node.cell else "concat"
            return f"{_RT}.{fn}([{rows}])"
        if isinstance(node, _Lambda):
            inner = _Emitter(self.vars | set(node.params))
            inner.functions = self.functions - set(node.params)
            inner.klass = self.klass
            inner.cap = self.cap or "_cap"
            used = _names_in(node.body) - set(node.params)
            # MATLAB captures the variables' values when the handle is made;
            # a Python lambda would read them when called.
            free = sorted(n for n in used if n in self.vars)
            inner.captured = (self.captured - set(node.params)) | set(free)
            params = ", ".join(_py_name(p) for p in node.params)
            # The caller's nargout reaches the call the body makes, as in
            # MATLAB: [a, b] = h() with h = @() f() asks f for two.
            expr = inner.expr(node.body, nargout="_nargout")
            if node.params and node.params[-1] == "varargin":
                fixed = ", ".join(_py_name(p) for p in node.params[:-1])
                lead = fixed + ", " if fixed else ""
                body = (f"(lambda {lead}*_va, _nargout=1: (lambda varargin: "
                        f"{expr})({_RT}.varargs(_va)))")
            else:
                lead = params + ", " if params else ""
                body = f"(lambda {lead}*, _nargout=1: {expr})"
            text = repr(node.text)
            names = ", ".join(_py_name(n) for n in free)
            keys = "".join(f"{_py_name(n)!r}, " for n in free)
            if self.cap:                 # nested: the outer one holds _cap
                if not free:
                    return f"{_RT}.anon({body}, {text})"
                # The outer lambda holds them: its parameters, or what it
                # captured (a closure variable, which locals() would miss).
                held = "".join(f"{_RT}.share({_py_name(n)}), " for n in free)
                return (f"{_RT}.anon((lambda {names}: {body})"
                        f"({held}), {text})")
            # Names that are not variables of this script may still be
            # variables of the workspace now; those are captured too, and a
            # variable made after the handle is not seen by it.
            dyn = sorted(n for n in used if n not in self.vars)
            dynkeys = "".join(f"{n!r}, " for n in dyn)
            names = ", ".join([*(_py_name(n) for n in free), "_cap"])
            return (f"{_RT}.anon((lambda {names}: {body})"
                    f"(*{_RT}.capture(locals(), ({keys})), "
                    f"{_RT}.capture_dyn(globals(), locals(), ({dynkeys}))), "
                    f"{text})")
        if isinstance(node, _Handle):
            # ``@max`` is the function, whatever variable has its name.
            if "." in node.name or _is_function_name(node.name) \
                    and node.name not in self.linked:
                return (f"{_RT}.function_handle({node.name!r}, globals(), "
                        f"locals())")
            return self._callee(node.name)
        raise MatlabSyntaxError("unsupported expression", node.line)

    def _field(self, node: _Field, call: bool) -> str:
        """``a.b``. ``call`` is False when it is about to be called with
        arguments, so that ``obj.method(x)`` is not run without ``x``."""
        key = (repr(node.name) if isinstance(node.name, str)
               else self.expr(node.name))
        target = node.target
        if isinstance(target, _Name) and target.name not in self.vars \
                and isinstance(node.name, str):
            # ``Counter.Max``, ``Shape.create(3)``: a class may be named.
            base = f"{_RT}.class_ref({target.name!r}, globals(), locals())"
        else:
            base = self.expr(target)
        return f"{_RT}.field({base}, {key}{'' if call else ', False'})"

    def _is_map_class(self, node) -> bool:
        """``containers.Map``, the class, unless ``containers`` is a variable."""
        return (isinstance(node, _Field) and node.name == "Map"
                and isinstance(node.target, _Name)
                and node.target.name == "containers"
                and "containers" not in self.vars)

    def _binary(self, node: _Bin, e) -> str:
        a, b = e(node.left), e(node.right)
        if node.op == "&&":
            return f"({_RT}.truth_sc({a}) and {_RT}.truth_sc({b}))"
        if node.op == "||":
            return f"({_RT}.truth_sc({a}) or {_RT}.truth_sc({b}))"
        fn = {
            "+": "plus", "-": "minus", "*": "mtimes", "/": "mrdivide",
            "\\": "mldivide", "^": "mpower", ".*": "times", "./": "rdivide",
            ".\\": "ldivide", ".^": "power", "==": "eq", "~=": "ne",
            "!=": "ne", "<": "lt", "<=": "le", ">": "gt", ">=": "ge",
            "&": "logical_and", "|": "logical_or",
        }[node.op]
        return f"{_RT}.{fn}({a}, {b})"


# ──────────────────────────────────────────────────────────────
#  Chunking
# ──────────────────────────────────────────────────────────────

def _last_line(s: _Stmt) -> int:
    return max(s.end_line or s.line, s.line)


def _group(program: list[_Stmt]) -> list[list[_Stmt]]:
    """Statements sharing a source line run (and echo) as one chunk."""
    groups: list[list[_Stmt]] = []
    for s in program:
        if groups and not isinstance(s, _Function) \
                and not isinstance(groups[-1][0], _Function) \
                and s.line <= max(_last_line(x) for x in groups[-1]):
            groups[-1].append(s)
        else:
            groups.append([s])
    return groups

"""
The help pages: hand-written, one Markdown file per function.

The website builds its command reference from docstrings; these pages are
written for the app alone, and the help window (:mod:`evans.ui.help`) shows
them. This module knows nothing about Qt, so the tests can read, check and
run every page headless.

A page lives in ``pages/<name>.md``, and ``<name>`` is its **topic**: the
function's own name, as typed (``step``, ``zeros``). That is what
``open_help(topic)`` receives, from F1 or from a Ctrl+click on a word in the
editor. A function page has exactly these parts, in this order::

    # step

    One sentence: what it does.

    ## Syntax

        step(sys)
        [y, t] = step(sys)

    ## Description

    Prose, lists, `code`, [links](impulse).

    ## Example

    ```matlab
    G = tf(1, [1 2 1]);
    step(G)
    ```

    ## See also

    [impulse](impulse) · [stepinfo](stepinfo)

A guide (:data:`GUIDES`) has the title and the sentence, then any ``##``
sections it likes. Anywhere, a fenced ``matlab`` block is an example: the
window gives it a Run button and the tests run it. A link whose target has
no ``:`` is another page's topic.
"""

from __future__ import annotations

import functools
import re
from dataclasses import dataclass, field
from pathlib import Path

from ..console import api

PAGES = Path(__file__).parent / "pages"

#: The landing page: what F1 opens with nothing under the cursor.
HOME = "index"

#: Pages that explain rather than document one function.
GUIDES: tuple[str, ...] = ("index", "s", "python", "not_in_evans", "classdef",
                           "shortcuts", "enter_a_plant", "read_the_margins",
                           "tune_a_pid", "build_a_diagram",
                           "export_a_figure")

#: The function pages, grouped as the index tree shows them. The control
#: groups are the console's own (``api._GROUPS``), so a command added there
#: without a page fails a test; after them come the control functions only
#: the MATLAB runtime has, and the MATLAB basics scripts lean on.
GROUPS: dict[str, tuple[str, ...]] = {
    **api._GROUPS,
    "Simulink models": ("new_system", "load_system", "open_system",
                        "save_system", "get_param", "set_param", "add_block",
                        "add_line", "delete_block", "find_system",
                        "close_system", "gcs", "delete_line"),
    "Model data": ("tfdata", "zpkdata", "ssdata", "evalfr", "freqresp",
                   "isstable", "covar", "get", "set", "c2dOptions",
                 "db", "mag2db", "db2mag", "getPeakGain", "issiso", "isct",
                 "isdt", "isproper", "ss2ss",
                 "hinfnorm", "gensig", "lsiminfo", "ord2", "filt", "piddata",
                 "db2pow", "pow2db"),
    "Block diagrams in code": ("connect", "sumblk", "append", "augstate",
                               "reg"),
    "More on a model": ("bodemag", "sigma", "rlocfind", "tzero", "d2d"),
    "Matrix equations": ("lyap", "dlyap", "care", "dare", "dlqr", "balreal",
                 "icare", "idare"),
    "Plot options": ("bodeoptions", "nyquistoptions", "timeoptions",
                     "pzoptions",
                 "sgrid", "zgrid"),
    "Arrays": ("zeros", "ones", "true", "false", "eye", "rand", "linspace", "logspace", "size",
               "length", "numel", "reshape", "repmat", "magic", "cat",
               "permute", "squeeze", "ndgrid", "ndims", "rot90",
               "ismatrix",
                 "accumarray", "blkdiag", "maxk", "mink", "mat2cell",
                 "toeplitz", "hankel", "perms", "issorted", "gradient",
                 "del2",
                 "unique", "flip", "fliplr", "flipud", "isempty", "randn",
                 "vertcat", "horzcat", "isrow", "iscolumn", "isvector",
                 "isscalar", "istril", "istriu", "isdiag", "topkrows", "hilb",
                 "invhilb",
                 "bsxfun", "shiftdim", "ipermute", "pascal", "hadamard",
                 "uniquetol", "ismembertol"),
    "Maths": ("abs", "sqrt", "exp", "sum", "mean", "max", "min", "sort",
              "find", "cumsum", "diff", "roots", "poly", "polyval", "conv",
              "inv", "det", "eig", "all", "ceil", "log10", "log2", "gt", "nan",
              "cummax", "cummin", "sec", "csc", "cot", "asinh", "acosh",
              "atanh", "sind", "cosd", "tand", "expm1", "log1p",
                 "fft2", "ifft2", "conv2", "gammainc", "besselj",
                 "integral3", "bvp4c", "pdepe", "gallery", "deval", "griddedInterpolant",
                 "scatteredInterpolant",
                 "cart2pol",
                 "round", "floor", "fix", "mod", "rem", "sign", "hypot",
                 "sin", "cos", "tan", "asin", "acos", "atan", "atan2",
                 "sinh", "cosh", "tanh", "log", "deg2rad", "rad2deg", "prod",
                 "cumprod", "cumtrapz", "any", "isnan", "isinf", "isfinite",
                 "angle", "conj", "real", "imag", "nextpow2", "pow2",
                 "realsqrt", "reallog", "realpow", "pol2cart", "cart2sph",
                 "sph2cart", "charpoly", "polyvalm",
                 "trigonometry", "constants", "residue"),
    "Plotting": ("plot", "figure", "gcf", "close", "clf", "subplot", "hold", "grid", "ngrid",
                 "title", "xlabel", "ylabel", "legend", "axis", "xlim", "ylim",
                 "semilogx", "tiledlayout", "nexttile", "yyaxis", "text",
                 "xline", "yline", "annotation", "colororder", "lines",
                 "exportgraphics", "semilogy", "loglog", "sgtitle", "saveas",
                 "print",
                 "findobj", "axes", "hggroup", "rotate3d",
                 "dataTipTextRow", "xticks", "line",
                 "cla"),
    "Plot types": ("scatter", "errorbar", "bar", "area", "fill", "patch", "pie",
                   "contour", "contourf", "quiver", "histogram", "stem",
                   "stairs",
                 "spy", "rectangle", "streamslice", "fcontour",
                 "fimplicit", "animatedline"),
    "3-D plots": ("plot3", "scatter3", "surf", "mesh", "quiver3", "view",
                  "zlabel", "zlim", "meshgrid", "peaks", "shading",
                 "fsurf", "contour3", "stem3", "trisurf", "sphere"),
    "Images and colour": ("imagesc", "image", "imshow", "colormap",
                          "colorbar", "caxis",
                 "imread", "imwrite", "imcrop", "imresize", "imbinarize",
                 "viscircles",
                 "graythresh"),
    "Symbolic": ("syms", "kroneckerDelta", "sym", "laplace", "ilaplace", "simplify", "expand",
                 "factor", "partfrac", "numden", "sym2poly", "subs", "int",
                 "limit", "solve", "double", "matlabFunction", "fplot",
                 "jacobian", "hessian", "symsum", "coeffs", "vpasolve",
                 "piecewise", "assume", "equationsToMatrix", "fourier",
                 "taylor", "collect", "combine", "rewrite", "poly2sym",
                 "str2sym", "symvar", "vpa", "latex", "pretty", "isAlways",
                 "lhs", "rhs", "ifourier", "laplacian", "curl", "divergence",
                 "heaviside", "dirac"),
    "Numeric types": ("int8", "int16", "int32", "int64", "uint8", "uint16",
                      "uint32", "uint64", "single", "logical", "cast",
                      "intmax", "intmin", "flintmax", "realmax", "realmin",
                      "isinteger", "isfloat", "idivide", "bitand", "bitor",
                      "bitxor", "bitshift", "bitcmp", "xor", "typecast",
                      "complex",
                 "isnumeric", "eps",
                 "isreal", "islogical",
                 "bitget", "bitset"),
    "Text": ("disp", "fprintf", "sprintf", "num2str",
                 "mat2str", "int2str", "splitlines"),
    "Session": ("clc", "clear", "tic", "toc",
                 "format",
                 "fullfile", "fileparts"),
    "Statistics": ("var", "mode", "cov", "corrcoef", "prctile", "quantile",
                   "skewness", "kurtosis", "movmean", "movmedian",
                   "smoothdata", "detrend", "normpdf", "normcdf", "norminv",
                   "ttest", "regress", "randi", "randperm", "rng", "range", "rms",
                   "bounds", "vecnorm", "normalize", "rescale",
                 "movstd", "zscore", "iqr", "mad", "binopdf", "mvnrnd",
                   "makedist", "pdf", "cdf", "icdf", "random",
                   "cvpartition", "training", "test",
                 "pca", "inpolygon", "polyarea",
                 "std", "median",
                 "movmin", "movmax", "movsum", "rssq", "geomean", "harmmean",
                 "isoutlier", "rmoutliers",
                 "distributions",
                 "histcounts", "discretize", "randsample", "corr", "ttest2",
                 "pdist", "pdist2", "squareform"),
    "Linear algebra": ("svd", "qr", "lu", "chol", "pinv", "null", "orth",
                       "expm", "logm", "sqrtm", "cross", "dot", "cond",
                       "triu", "tril", "circshift", "sub2ind", "ind2sub",
                       "normest",
                 "rref", "schur", "issymmetric", "pagemtimes",
                 "kron", "norm", "rank", "trace", "diag", "compan", "vander",
                 "rcond", "linsolve", "sylvester", "hess"),
    "Strings": ("strsplit", "strjoin", "strtrim", "strrep", "regexp",
                "regexpi", "regexprep", "contains", "startsWith", "endsWith",
                "split", "join", "upper", "lower", "pad", "strfind",
                "strncmp", "strncmpi", "blanks", "deblank", "isspace",
                "isletter", "isstrprop", "string", "strlength", "isstring",
                "strtok", "strvcat",
                 "replace", "erase", "extractAfter", "extractBefore",
                 "extractBetween", "strip", "count", "compose", "sscanf",
                 "validatestring", "ismissing", "rmmissing", "fillmissing",
                 "cellstr", "strings",
                 "strcmp", "strcmpi", "strcat", "str2double", "str2num",
                 "ischar",
                 "reverse", "insertAfter", "insertBefore", "eraseBetween",
                 "replaceBetween"),
    "Cells and structs": ("cellfun", "arrayfun", "cell2mat", "struct2cell",
                          "cell2struct", "isfield", "rmfield", "orderfields",
                          "getfield", "setfield", "iscellstr", "deal",
                          "isequal", "isequaln", "ismember", "struct2table",
                          "union", "intersect", "setdiff", "setxor",
                 "struct", "fieldnames", "cell", "num2cell",
                 "iscell", "isstruct"),
    "Data files": ("readmatrix", "writematrix", "readtable", "writetable",
                   "table", "fopen", "fclose", "fgetl", "textscan",
                   "save", "load",
                   "jsondecode", "jsonencode", "csvread", "csvwrite",
                   "dlmread", "dlmwrite", "xlsread", "xlswrite", "sheetnames",
                   "array2table", "table2array", "height", "width", "istable",
                   "fgets", "feof", "frewind", "ftell", "fseek", "fscanf",
                   "fread", "fwrite", "fileread"),
    "Tables and dates": ("datetime", "duration", "seconds", "minutes", "hours",
                           "days", "years", "milliseconds", "caldays",
                           "calmonths", "calyears", "year", "month", "day",
                           "hour", "minute", "second", "weekday", "between",
                           "dateshift", "isbetween", "isdatetime", "isduration",
                           "istimetable", "timetable", "array2timetable", "retime",
                           "table2timetable", "timetable2table", "timerange",
                           "sortrows", "head", "tail", "summary", "removevars",
                           "addvars", "renamevars", "movevars", "innerjoin",
                           "outerjoin", "findgroups", "splitapply",
                           "groupsummary", "varfun", "rowfun", "table2cell",
                           "cell2table", "table2struct", "fitlm", "predict",
                 "isweekend", "ymd", "hms", "eomday"),
    "Signal processing": ("filtfilt", "fir1",
                          "lowpass", "highpass", "bandpass", "bandstop",
                          "pwelch", "hann", "xcorr",
                          "resample", "hamming", "blackman", "hanning",
                          "kaiser", "rectwin", "triang", "bartlett", "window",
                          "fir2", "designfilt", "periodogram", "spectrogram",
                          "decimate", "impz", "grpdelay", "fft", "ifft",
                          "filter", "freqz", "findpeaks", "butter",
                          "cheby1", "ellip",
                 "square", "chirp", "unwrap",
                 "deconv",
                 "windows",
                 "fftshift", "ifftshift", "downsample", "upsample",
                 "medfilt1", "cconv", "sinc", "sawtooth", "dct", "idct",
                 "tf2zp", "zp2tf"),
    "Audio": ("audioread", "audiowrite", "audioinfo", "sound", "soundsc",
              "audioplayer", "play", "playblocking", "stop",
              "isplaying"),
    "Fitting and optimisation": ("fit", "lsqcurvefit", "fsolve", "fmincon",
                                 "linprog", "integral", "spline",
                                 "optimoptions", "fminunc", "lsqnonlin",
                                 "intlinprog", "quadprog", "quadgk",
                                 "integral2", "polyder", "polyint", "pchip",
                                 "ppval", "interp2", "griddata",
                                 "coeffvalues", "coeffnames", "confint", "interp1",
                                 "trapz", "ode45", "fzero", "fminsearch",
                                 "optimplotfval",
                 "polyfit", "odeset", "ode15s", "optimset",
                 "fminbnd", "lsqnonneg", "optimget", "mkpp", "unmkpp", "makima"),
    "System": ("help", "who", "whos", "dir", "exist", "datestr", "nchoosek",
               "dec2bin", "which", "open", "edit", "ls", "delete", "copyfile", "movefile",
               "mkdir", "rmdir", "system", "getenv", "setenv", "computer",
               "ispc", "ismac", "isunix", "pause", "clock", "now", "date",
               "datenum", "datevec", "bin2dec", "dec2hex", "hex2dec",
               "dec2base", "base2dec", "cd", "pwd", "addpath", "genpath",
               "path", "pathsep", "filesep", "tempdir", "tempname",
               "matlabroot", "isMATLABReleaseOlderThan", "version", "ver", "run", "mfilename"),
    "Language": ("eval", "evalin", "feval", "str2func", "func2str", "nargin",
                 "inputname",
                 "nargout", "validateattributes", "assignin", "lastwarn",
                 "getReport",
                 "arguments", "narginchk",
                 "error", "warning",
                 "class",
                 "operators",
                 "MException", "throw", "rethrow", "assert", "evalc"),
    "Input parsing": ("inputParser", "addRequired", "addOptional",
                      "addParameter", "parse",
                 "validators"),
    "Maps": ("containers", "isKey", "keys", "values", "remove"),
    "Sparse matrices": ("sparse", "speye", "spalloc", "spones", "sprand",
                        "spdiags", "spfun", "full", "issparse", "nnz",
                        "nonzeros", "nzmax", "pcg", "gmres", "bicgstab",
                        "bicg", "minres", "eigs", "svds"),
    "Dialogs and input": ("uigetfile", "uiputfile", "uigetdir", "inputdlg",
                          "questdlg", "listdlg", "msgbox", "errordlg",
                          "warndlg", "helpdlg", "waitbar", "ginput", "input",
                          "keyboard"),
    "Categorical arrays": ("categorical", "categories", "countcats"),
    "Classes": ("properties", "methods", "ismethod", "isprop", "isvalid",
                "isobject", "addlistener", "notify", "copy",
                 "isa"),
    "Special functions": ("factorial", "primes", "isprime", "gcd", "lcm",
                          "erf", "erfc", "erfinv", "erfcinv", "gamma",
                          "gammaln", "beta", "betaln", "nthroot"),
}

#: The parts of a function page, in order.
SECTIONS = ("Syntax", "Description", "Example", "See also")

_FENCE = re.compile(r"^```(\w*)\s*$")


class PageError(ValueError):
    """A page that does not follow the format."""


@dataclass
class Page:
    """One page, parsed."""
    topic:    str
    title:    str
    summary:  str
    #: ``(heading, blocks)`` in order. A block is ``("text", markup)``,
    #: ``("code", source)`` for an indented block, or ``("example", source)``
    #: for a fenced ``matlab`` block.
    sections: list[tuple[str, list[tuple[str, str]]]] = field(
        default_factory=list)

    @property
    def examples(self) -> list[str]:
        return [text for _, blocks in self.sections
                for kind, text in blocks if kind == "example"]

    @property
    def links(self) -> list[str]:
        """Every other page this one links to."""
        out = [self.summary] + [text for _, blocks in self.sections
                                for kind, text in blocks if kind == "text"]
        return [url for chunk in out
                for url in re.findall(r"\]\(([^)]+)\)", chunk)
                if ":" not in url]

    def section(self, heading: str) -> list[tuple[str, str]]:
        for name, blocks in self.sections:
            if name == heading:
                return blocks
        return []

    def text(self) -> str:
        """Everything a search should match, as plain text."""
        parts = [self.topic, self.title, self.summary]
        for heading, blocks in self.sections:
            parts.append(heading)
            parts += [text for _, text in blocks]
        return "\n".join(parts)


def topics() -> list[str]:
    """Every topic with a page, guides first, then in the index's order."""
    listed = [*GUIDES, *(n for names in GROUPS.values() for n in names)]
    on_disk = {p.stem for p in PAGES.glob("*.md")}
    return [n for n in listed if n in on_disk] + sorted(on_disk - set(listed))


def group_of(topic: str) -> str | None:
    for group, names in GROUPS.items():
        if topic in names:
            return group
    return "Guides" if topic in GUIDES else None


def _shared() -> dict[str, str]:
    """A name without a page of its own, and the page of its family."""
    families = {
        "operators": "plus minus times mtimes rdivide ldivide mrdivide mldivide power "
                     "mpower uminus uplus ctranspose transpose colon eq ne lt le ge and or not",
        "distributions": " ".join(
            f"{name}{kind}" for kind in ("pdf", "cdf", "inv", "rnd") for name in
            "norm logn unif exp gam wbl rayl beta t chi2 f bino poiss geo unid".split()),
        "windows": "bartlett barthannwin blackmanharris bohmanwin chebwin flattopwin "
                   "gausswin nuttallwin parzenwin triang tukeywin",
        "validators": " ".join("mustBe" + name for name in (
            "A File Finite Float Folder GreaterThan GreaterThanOrEqual InRange Integer "
            "LessThan LessThanOrEqual Member Negative Nonempty NonNan Nonnegative "
            "Nonpositive Nonzero NonzeroLengthText Numeric NumericOrLogical Positive "
            "Real ScalarOrEmpty Text TextScalar Vector").split()),
        "colormap": "autumn bone cool copper gray hot hsv jet parula pink spring summer "
                    "turbo winter",
        "trigonometry": "acosd asind atand atan2d secd cscd cotd acot acotd acoth acsc "
                        "acscd acsch asec asecd asech coth csch sech sinpi cospi",
        "constants": "pi i j inf Inf NaN",
        "xticks": "yticks zticks xticklabels yticklabels zticklabels",
        "besselj": "besselh besseli besselk bessely",
        "bode": "bodeplot", "step": "stepplot", "impulse": "impulseplot",
        "nyquist": "nyquistplot", "rlocus": "rlocusplot", "pzmap": "pzplot",
        "movsum": "movprod movvar",
        "ode45": "ode23 ode113", "ode15s": "ode23s ode23t ode23tb",
        "integral": "quad quadl", "integral2": "dblquad quad2d", "integral3": "triplequad",
    }
    return {name: page for page, names in families.items() for name in names.split()}


SHARED = _shared()


def path(topic: str) -> Path:
    return PAGES / f"{topic}.md"


def load(topic: str) -> Page | None:
    """The page for ``topic``, or None when there is none."""
    if not re.fullmatch(r"[A-Za-z_][\w-]*", topic or ""):
        return None
    file = path(topic)
    if not file.is_file() and topic in SHARED:
        topic, file = SHARED[topic], path(SHARED[topic])
    if not file.is_file():
        return None
    return parse(file.read_text(encoding="utf-8"), topic)


def _plain(text: str) -> str:
    """Lower case, a hyphen as a space: "steady state" finds "steady-state"."""
    return " ".join(text.lower().replace("-", " ").split())


@functools.lru_cache(maxsize=1)
def _texts() -> dict[str, str]:
    pages = ((topic, load(topic)) for topic in topics())
    return {topic: _plain(page.text()) for topic, page in pages if page}


def matching(query: str) -> list[str]:
    """The topics whose page says ``query``; a title that does comes first."""
    query = _plain(query)
    if not query:
        return []
    found = [t for t, text in _texts().items() if query in text]
    return sorted(found, key=lambda t: query not in t.lower())


def parse(source: str, topic: str) -> Page:
    """Read a page. A function page must have :data:`SECTIONS`, in order."""
    lines = source.replace("\r\n", "\n").split("\n")
    i = _skip_blank(lines, 0)
    if i >= len(lines) or not lines[i].startswith("# "):
        raise PageError(f"{topic}: the first line must be '# title'")
    title = lines[i][2:].strip()
    i = _skip_blank(lines, i + 1)
    summary_lines = []
    while i < len(lines) and lines[i].strip() and \
            not lines[i].startswith("#"):
        summary_lines.append(lines[i].strip())
        i += 1
    if not summary_lines:
        raise PageError(f"{topic}: no one-sentence summary under the title")
    page = Page(topic, title, " ".join(summary_lines))

    while True:
        i = _skip_blank(lines, i)
        if i >= len(lines):
            break
        line = lines[i]
        if not line.startswith("## "):
            raise PageError(f"{topic}: line {i + 1}: expected a '## ' "
                            f"heading, found {line!r}")
        heading = line[3:].strip()
        i, blocks = _blocks(lines, i + 1, topic)
        page.sections.append((heading, blocks))

    if topic not in GUIDES:
        headings = tuple(h for h, _ in page.sections)
        if headings != SECTIONS:
            raise PageError(f"{topic}: sections are {headings}, "
                            f"expected {SECTIONS}")
        if not page.examples:
            raise PageError(f"{topic}: the Example section has no "
                            f"```matlab block")
    return page


def _skip_blank(lines: list[str], i: int) -> int:
    while i < len(lines) and not lines[i].strip():
        i += 1
    return i


def _blocks(lines: list[str], i: int, topic: str):
    """The blocks of one section, up to the next ``##`` or the end."""
    blocks: list[tuple[str, str]] = []
    while True:
        i = _skip_blank(lines, i)
        if i >= len(lines) or lines[i].startswith("## "):
            return i, blocks
        line = lines[i]
        if line.startswith("#"):
            raise PageError(f"{topic}: line {i + 1}: only '#' and '##' "
                            f"headings are allowed")
        fence = _FENCE.match(line)
        if fence:
            if fence.group(1) not in ("matlab", ""):
                raise PageError(f"{topic}: line {i + 1}: a fenced block "
                                f"is 'matlab' or plain")
            end = i + 1
            while end < len(lines) and not lines[end].startswith("```"):
                end += 1
            if end >= len(lines):
                raise PageError(f"{topic}: line {i + 1}: unclosed ```")
            body = "\n".join(lines[i + 1:end]).strip("\n")
            blocks.append(("example" if fence.group(1) == "matlab"
                           else "code", body))
            i = end + 1
        elif line.startswith("    "):
            end = i
            while end < len(lines) and (lines[end].startswith("    ")
                                        or not lines[end].strip()):
                end += 1
            body = "\n".join(text[4:] for text in lines[i:end])
            blocks.append(("code", body.strip("\n")))
            i = end
        else:
            end = i
            while end < len(lines) and lines[end].strip() \
                    and not lines[end].startswith(("#", "```", "    ")):
                end += 1
            # A list keeps its line breaks; a paragraph's are joined later.
            blocks.append(("text", "\n".join(lines[i:end])))
            i = end

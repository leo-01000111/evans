# sprintf

Format values into text and return it, without printing.

## Syntax

    str = sprintf(formatSpec, A1, A2, ...)

## Description

`sprintf` takes the same format and arguments as [fprintf](fprintf) and returns the text instead of printing it. A format given as a string (`"%d"`) returns a string, one given as a character vector (`'%d'`) returns a character vector. `%s` of a whole number writes the character with that code, so `sprintf('%s', 65)` is `'A'`. The conversions (`%d`, `%f`, `%e`, `%g`, `%s`, `%c`, `%%`), the widths and precisions, the escapes such as `\n`, and the reuse of the format for vector arguments all work the same way.

Use it to build a plot title or legend entry that includes a number, or a label you print later with [disp](disp). For a single number with default formatting, [num2str](num2str) is shorter.

A number conversion given text takes it one character at a time, as the character codes: `sprintf('%d', 'a')` is `'97'` and `sprintf('%d,', 'abc')` is `'97,98,99,'`; `%s` and `%c` write the text itself. A `*` for the width or precision takes it from the arguments, `sprintf('%*d', 5, 3)` is `'    3'`; the length modifiers `l` and `h` (`%ld`) are accepted and change nothing, and a precision on an integer conversion sets the minimum number of digits, `sprintf('%.3d', 5)` is `'005'`.

`Inf`, `-Inf` and `NaN` are written as such by every numeric conversion (`%d`, `%f`, `%g`, `%e`: `sprintf('%d', Inf)` is `Inf`), padded with blanks to the width; `+` gives `+Inf`.

## Example

```matlab
s = sprintf('Kp = %.2f', 2.5)
```

```matlab
Kp = 4;
T = feedback(tf(Kp, [1 3 2]), 1);
step(T)
title(sprintf('Closed loop, Kp = %g', Kp))
```

## See also

[fprintf](fprintf) · [num2str](num2str) · [disp](disp) · [title](title) · [legend](legend)

# string

Convert to a string array.

## Syntax

    S = string(A)

## Description

A string (`"abc"`) is one element holding text, unlike a character vector (`'abc'`) with one element per character. `string(A)` turns a character vector into a string, a cell array of text into a string array, and numbers into their text. `string(d)` of a datetime (or duration) is a string in its display format, and `string(d, fmt)` uses the datetime format `fmt`, for example `string(d, 'yyyy-MM-dd')`; `char(d, fmt)` does the same and returns a character vector; for an array of datetimes or durations `char(d)` is a character matrix with one row per element, padded with blanks, and `string(d)` a string array of the same size. `class` says `string`, `numel("abc")` is 1, `+` joins strings and `==` compares them.

## Example

```matlab
s = string('hello')
t = ["a" "bc"]
numel(t)
s + " world"
```

## See also

[strlength](strlength) · [isstring](isstring) · [join](join)

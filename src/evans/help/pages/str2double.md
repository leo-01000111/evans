# str2double

Turn text into a number.

## Syntax

    x = str2double(s)

## Description

`NaN` when the text is not a number. A cell array gives an array of the same size. It only reads numbers, where [str2num](str2num) runs the text as code.

## Example

```matlab
str2double('3.7e-2')
str2double({'1', 'two', '3'})
```

## See also

[str2num](str2num) · [num2str](num2str) · [isnan](isnan)

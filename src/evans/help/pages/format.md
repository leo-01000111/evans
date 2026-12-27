# format

How many digits the console shows.

## Syntax

    format short
    format long
    format

## Description

`format long` shows about 16 digits and `format short`, the default, about 5. Other formats such as `shortG`, `longG`, `shortE` and `bank` exist too. Only the display changes, never the numbers themselves.

## Example

```matlab
format long
pi
format short
pi
```

## See also

[disp](disp) · [fprintf](fprintf) · [num2str](num2str)

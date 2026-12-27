# rem

Remainder after division, with the sign of the dividend.

## Syntax

    R = rem(A, B)

## Description

`rem(A, B)` is `A - fix(A/B)*B`, element by element. It equals [mod](mod) when both have the same sign; `rem(-1, 3)` is -1 where `mod(-1, 3)` is 2.

## Example

```matlab
rem([5 -1 6], 3)
```

## See also

[mod](mod) · [fix](fix)

# pow2

Two to a power, or a number scaled by it.

## Syntax

    y = pow2(e)
    y = pow2(f, e)

## Description

`pow2(e)` is `2.^e`. `pow2(f, e)` is `f .* 2.^e`; with the two outputs of [log2](log2) it gives the number back.

## Example

```matlab
pow2(3)
[f, e] = log2(10);
pow2(f, e)
```

## See also

[log2](log2) · [nextpow2](nextpow2)

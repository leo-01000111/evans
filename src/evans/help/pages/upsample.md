# upsample

Put zeros between samples.

## Syntax

    y = upsample(x, n)
    y = upsample(x, n, offset)

## Description

`upsample(x, n)` puts `n - 1` zeros after each sample. Use [resample](resample) for a signal with values in between.

## Example

```matlab
upsample([1 2 3], 2)
```

## See also

[downsample](downsample) · [resample](resample)

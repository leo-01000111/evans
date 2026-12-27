# downsample

Keep every n-th sample.

## Syntax

    y = downsample(x, n)
    y = downsample(x, n, offset)

## Description

`downsample(x, n)` keeps the first sample and every `n`-th after it. It does not filter first, so faster parts of the signal fold back; [decimate](decimate) filters.

## Example

```matlab
downsample(1:6, 2)
downsample(1:6, 2, 1)
```

## See also

[upsample](upsample) · [decimate](decimate) · [resample](resample)

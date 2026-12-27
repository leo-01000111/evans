# isct

Whether a system is continuous in time.

## Syntax

    b = isct(sys)

## Description

True for a system without a sample time, false for a sampled one. [isdt](isdt) is the opposite.

## Example

```matlab
isct(tf(1, [1 1]))
isct(tf(1, [1 -0.5], 0.1))
```

## See also

[isdt](isdt) · [c2d](c2d)

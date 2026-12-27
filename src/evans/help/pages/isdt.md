# isdt

Whether a system is sampled.

## Syntax

    b = isdt(sys)

## Description

True for a system with a sample time. [isct](isct) is the opposite.

## Example

```matlab
isdt(c2d(tf(1, [1 1]), 0.1))
```

## See also

[isct](isct) · [c2d](c2d)

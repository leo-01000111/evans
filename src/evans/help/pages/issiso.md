# issiso

Whether a system has one input and one output.

## Syntax

    b = issiso(sys)

## Description

Many commands, such as [rlocus](rlocus) and [margin](margin), work on one channel at a time and want such a system.

## Example

```matlab
issiso(tf(1, [1 1]))
issiso(ss(-eye(2), eye(2), eye(2), 0))
```

## See also

[isstable](isstable) · [isct](isct) · [size](size)

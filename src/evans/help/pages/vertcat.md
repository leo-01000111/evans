# vertcat

Join arrays one below the other.

## Syntax

    C = vertcat(A1, A2, ...)

## Description

`vertcat(A, B)` is `[A; B]`. The arrays need the same number of columns, and character arrays rows of one length; [strvcat](strvcat) pads text.

## Example

```matlab
vertcat([1 2], [3 4])
```

## See also

[horzcat](horzcat) · [cat](cat)

# makima

A smooth curve through points that does not overshoot much.

## Syntax

    yq = makima(x, y, xq)

## Description

`makima` bends less than [spline](spline) next to a step and more softly than [pchip](pchip).

## Example

```matlab
makima([1 2 3 4 5], [0 0 1 1 1], 2.5)
```

## See also

[interp1](interp1) · [spline](spline) · [pchip](pchip)

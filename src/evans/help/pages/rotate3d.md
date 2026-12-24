# rotate3d

Turn a 3-D plot with the mouse.

## Syntax

    rotate3d on
    h = rotate3d

## Description

3-D plots in Evans always turn when dragged, so `rotate3d` has nothing to switch. It is accepted so that scripts which call it run.

## Example

```matlab
surf(peaks(20))
rotate3d on
```

## See also

[view](view) · [surf](surf)

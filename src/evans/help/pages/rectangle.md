# rectangle

Draw a rectangle, a rounded one or an ellipse.

## Syntax

    rectangle('Position', [x y w h])
    rectangle(..., 'Curvature', c, 'FaceColor', color)

## Description

`Curvature` runs from 0 for sharp corners to 1 for an ellipse.

## Example

```matlab
rectangle('Position', [0 0 2 1], 'Curvature', 0.3)
axis equal
```

## See also

[patch](patch)

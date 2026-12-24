# graythresh

The level that best splits a picture in two.

## Syntax

    level = graythresh(A)

## Description

`graythresh` picks the level from 0 to 1 by Otsu's method: the one that separates the dark and the bright pixels most.

## Example

```matlab
A = [0.1 0.2; 0.8 0.9];
level = graythresh(A)
```

## See also

[imbinarize](imbinarize)

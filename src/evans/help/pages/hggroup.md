# hggroup

Group graphics objects.

## Syntax

    g = hggroup
    g = hggroup(ax)

## Description

`hggroup` is an object that holds others: plot with `'Parent', g`, or set a line's `Parent` to `g`. A property set on the group is set on everything in it, [delete](delete) removes it all, and the legend shows it as one entry when it has a `DisplayName`.

## Example

```matlab
g = hggroup;
plot(1:3, 1:3, 'Parent', g);
plot(1:3, 3:-1:1, 'Parent', g);
g.DisplayName = 'Both lines';
legend show
```

## See also

[plot](plot) · [patch](patch) · [legend](legend)

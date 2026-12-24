# dataTipTextRow

A row of a plot's data tips.

## Syntax

    row = dataTipTextRow(label, value)
    row = dataTipTextRow(label, value, format)

## Description

`dataTipTextRow` makes a row for `h.DataTipTemplate.DataTipRows`. Evans keeps the rows, so scripts that set them run, but its plots show only the coordinates under the mouse.

## Example

```matlab
h = plot(1:3, [2 4 8]);
h.DataTipTemplate.DataTipRows(end+1) = dataTipTextRow('Name', {'a', 'b', 'c'});
```

## See also

[plot](plot) · [scatter](scatter)

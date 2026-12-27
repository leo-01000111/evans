# fullfile

Join folder and file names into a path.

## Syntax

    f = fullfile(part1, part2, ...)

## Description

`fullfile` puts the separator of the computer it runs on between the parts, and no second one where a part already has it.

## Example

```matlab
f = fullfile('data', 'run1', 'step.csv')
```

## See also

[fileparts](fileparts) · [pwd](pwd) · [exist](exist)

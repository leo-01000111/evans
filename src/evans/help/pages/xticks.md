# xticks

Set where the ticks of the x axis are.

## Syntax

    xticks(v)
    xticklabels(names)
    v = xticks

## Description

`yticks`, `zticks` and their labels work the same way. `xticks('auto')` goes back.

## Example

```matlab
plot(1:5)
xticks([1 3 5])
xticklabels({'low', 'mid', 'high'})
```

## See also

[xlim](xlim)

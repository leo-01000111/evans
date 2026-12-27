# get

Read a property of a model.

## Syntax

    value = get(sys, 'PropertyName')
    s = get(sys)

## Description

`get(sys, 'Ts')` returns the property of a `tf`, `zpk` or `ss` model, the same value as `sys.Ts`. The name is not case sensitive. The properties are `Ts`, `Numerator`, `Denominator`, `Variable`, `TimeUnit`, `A`, `B`, `C`, `D`, the delays, and the names (`InputName`, `OutputName`, `StateName`; empty until set).

`get(sys)` with no name returns a struct of all the properties of the model. `get(h, name)` reads a property of a figure, of axes or of a line, such as `get(gca, 'XLim')`.

## Example

```matlab
G = tf(1, [1 1], 0.1);
get(G, 'Ts')
```

## See also

[set](set) · [tf](tf) · [ss](ss)

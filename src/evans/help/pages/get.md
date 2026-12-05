# get

Read a property of a model.

## Syntax

    value = get(sys, 'PropertyName')

## Description

`get(sys, 'Ts')` returns the property of a `tf`, `zpk` or `ss` model, the same value as `sys.Ts`. The name is not case sensitive. The properties are `Ts`, `Numerator`, `Denominator`, `Variable`, `TimeUnit`, `A`, `B`, `C`, `D`, the delays, and the (empty) names.

`get` reads models only. Graphics properties are not available in Evans yet, and `get(sys)` without a name is not supported.

## Example

```matlab
G = tf(1, [1 1], 0.1);
get(G, 'Ts')
```

## See also

[set](set) · [tf](tf) · [ss](ss)

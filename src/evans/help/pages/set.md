# set

Change a property of a model.

## Syntax

    sys2 = set(sys, 'PropertyName', value, ...)
    sys.PropertyName = value

## Description

Models are values: `set` returns a changed copy and leaves `sys` as it was, so write `G = set(G, 'Ts', 0.1)`. The call `set(G, ...)` without an output is an error. The dot form `G.Ts = 0.1` changes the variable itself.

These properties can be set: `Ts` (a sample time; `-1` means unspecified, `0` continuous), `Numerator` and `Denominator` of a SISO `tf` (a vector or a one-element cell), and `A`, `B`, `C`, `D` of an `ss`. Setting `InputName`, `OutputName`, `StateName`, `Name` or `Notes` is not supported yet. Setting `Ts` only changes the sample time; it does not convert the model (use `c2d` for that).

`set` works on models only, not on graphics handles.

## Example

```matlab
G = tf(1, [1 1]);
G.Ts = 0.1;
H = set(G, 'Ts', 0.5);
```

## See also

[get](get) · [c2d](c2d) · [tf](tf)

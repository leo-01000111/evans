# set

Change a property of a model.

## Syntax

    sys2 = set(sys, 'PropertyName', value, ...)
    set(sys, 'PropertyName', value, ...)
    sys.PropertyName = value

## Description

With an output, `set` returns a changed copy and leaves `sys` as it was. Without one, `set(G, 'Ts', 0.1)` changes the variable `G` itself, as in MATLAB (another variable that held the same model is not touched). The dot form `G.Ts = 0.1` does the same.

These properties can be set: `Ts` (a sample time; `-1` means unspecified, `0` continuous), `Numerator` and `Denominator` of a `tf` (a vector or a one-element cell for a SISO model, a cell array of the model's size for a MIMO one), `A`, `B`, `C`, `D` of an `ss`, and `InputName`, `OutputName` and `StateName` (a character vector for one signal, a cell array of character vectors otherwise). Setting `Name` or `Notes` is not supported yet. Setting `Ts` only changes the sample time; it does not convert the model (use `c2d` for that).

`set` works on models only, not on graphics handles.

## Example

```matlab
G = tf(1, [1 1]);
G.Ts = 0.1;
H = set(G, 'Ts', 0.5);
```

## See also

[get](get) · [c2d](c2d) · [tf](tf)

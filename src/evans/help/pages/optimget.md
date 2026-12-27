# optimget

Read one option.

## Syntax

    v = optimget(options, name)
    v = optimget(options, name, default)

## Description

`options` comes from [optimset](optimset). `default` is given back when the option has not been set.

## Example

```matlab
o = optimset('TolX', 1e-8);
optimget(o, 'TolX')
```

## See also

[optimset](optimset) · [optimoptions](optimoptions)

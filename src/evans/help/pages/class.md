# class

The type of a value.

## Syntax

    c = class(x)

## Description

`class(x)` is the name of the type of `x`: `double`, `char`, `string`, `logical`, `cell`, `struct`, `function_handle`, `int8`, `tf`, `ss` and so on. [isa](isa) tests for one type.

## Example

```matlab
class(pi)
class('text')
class(tf(1, [1 1]))
```

## See also

[isa](isa) · [isnumeric](isnumeric) · [ischar](ischar)

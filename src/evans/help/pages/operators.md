# operators

The function form of the arithmetic, comparison and logical operators.

## Syntax

    plus(a, b)       a + b
    minus(a, b)      a - b
    times(a, b)      a .* b
    mtimes(a, b)     a * b
    rdivide(a, b)    a ./ b
    ldivide(a, b)    a .\ b
    mrdivide(a, b)   a / b
    mldivide(a, b)   a \ b
    power(a, b)      a .^ b
    mpower(a, b)     a ^ b
    uminus(a)        -a
    uplus(a)         +a
    ctranspose(a)    a'
    transpose(a)     a.'
    colon(a, b)      a:b
    eq, ne           ==, ~=
    lt, le, gt, ge   <, <=, >, >=
    and, or, not     &, |, ~

## Description

Each operator can also be called by name. That is how one is handed to another function, as in `bsxfun(@plus, a, b)` or `cellfun(@times, a, b)`.

The operators with a dot work element by element. A number goes with every element of an array, and a row with a column gives a matrix. `*`, `/`, `\` and `^` follow matrix algebra: `A\b` solves `A*x = b`.

`a'` transposes and changes the sign of imaginary parts; `a.'` only transposes. `&` and `|` work on whole arrays; `&&` and `||`, which have no function form, take single values and skip the right side when the left one decides.

## Example

```matlab
plus(2, 3)
mtimes([1 2; 3 4], [1; 1])
cellfun(@times, {1, 2}, {3, 4})
```

## See also

[gt](gt) · [inv](inv) · [isequal](isequal) · [any](any) · [all](all)

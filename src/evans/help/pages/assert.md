# assert

Stop when a condition does not hold.

## Syntax

    assert(cond)
    assert(cond, message, ...)

## Description

Nothing happens when `cond` is true. The message takes values as [sprintf](sprintf) does.

## Example

```matlab
K = 2;
assert(K > 0, 'The gain is %g', K)
```

## See also

[error](error) · [warning](warning) · [validators](validators)

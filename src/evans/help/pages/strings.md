# strings

An array of empty strings.

## Syntax

    S = strings(n)
    S = strings(m, n)

## Description

Useful to make room before a loop fills it.

## Example

```matlab
S = strings(1, 3);
for k = 1:3
    S(k) = "x" + k;
end
S
```

## See also

[string](string) · [zeros](zeros)

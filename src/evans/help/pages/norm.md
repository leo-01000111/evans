# norm

Length of a vector, or norm of a matrix or a system.

## Syntax

    n = norm(v)
    n = norm(v, p)
    n = norm(A)
    n = norm(A, 'fro')
    n = norm(sys)
    n = norm(sys, Inf)

## Description

For a vector, `norm(v)` is its length, `sqrt(sum(abs(v).^2))`. `norm(v, 1)` is the sum of the absolute values and `norm(v, Inf)` the largest. For a matrix, `norm(A)` is the largest singular value; `1`, `Inf` and `'fro'` give the other usual norms.

For a system, `norm(sys)` is the H2 norm and `norm(sys, Inf)` the largest gain over all frequencies, as [getPeakGain](getPeakGain) gives.

## Example

```matlab
norm([3 4])
norm(tf(1, [1 0.4 1]), Inf)
```

## See also

[svd](svd) · [cond](cond) · [abs](abs) · [getPeakGain](getPeakGain)

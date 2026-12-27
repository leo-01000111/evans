# inv

Inverse of a square matrix.

## Syntax

    B = inv(A)

## Description

`inv(A)` returns the matrix `B` with `A*B = B*A = I`. `A` must be square; a scalar gives its reciprocal.

A singular matrix gives the warning "Matrix is singular to working precision." and a matrix of `Inf`, as in MATLAB. A nearly singular matrix returns a result with large, unreliable entries.

`inv(sys)` of a model (`tf`, `zpk`, `ss`; a `zpk` model is a `tf` in Evans, see [zpk](zpk), so its inverse is one too) with as many inputs as outputs is the model of the inverse system: a transfer function swaps numerator and denominator, a square matrix of them is inverted as a matrix, and a state-space model needs an invertible `D` matrix (otherwise: "The D matrix of the model must be invertible to compute its inverse.").

To solve `A*x = b`, the backslash `A\b` is faster and more accurate than `inv(A)*b`. A common control use is the steady-state gain of a state-space model, `-C*inv(A)*B + D`, which [dcgain](dcgain) computes for you.

## Example

```matlab
A = [0 1; -2 -3];
B = [0; 1];
C = [1 0];
Ainv = inv(A)
-C * Ainv * B
```

## See also

[det](det) · [eig](eig) · [dcgain](dcgain) · [ss](ss) · [eye](eye)

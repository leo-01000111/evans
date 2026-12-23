# mvnrnd

Random vectors from a normal distribution.

## Syntax

    R = mvnrnd(mu, Sigma, n)

## Description

Each of the `n` rows is one vector. `mvnpdf(X, mu, Sigma)` is the density.

## Example

```matlab
R = mvnrnd([0 0], [1 0.5; 0.5 1], 3);
size(R)
```

## See also

[randi](randi)

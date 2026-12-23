# pca

Principal component analysis.

## Syntax

    coeff = pca(X)
    [coeff, score, latent, tsquared, explained, mu] = pca(X)

## Description

Rows of `X` are observations. The columns of `coeff` are the components, the one with the most variance first, with the largest entry of each positive.

## Example

```matlab
coeff = pca([1 2; 3 4; 5 7])
```

## See also

[svd](svd) · [cov](cov)

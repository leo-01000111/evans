# isMATLABReleaseOlderThan

Compare with a MATLAB release.

## Syntax

    tf = isMATLABReleaseOlderThan(release)

## Description

True when `release`, such as `"R2024a"`, is later than R2023a, the release Evans's results are checked against. Evans has some newer functions too, so test for the function itself with [exist](exist) where you can.

## Example

```matlab
isMATLABReleaseOlderThan("R2020b")
```

## See also

[version](version) · [exist](exist)

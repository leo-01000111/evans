# conv2

Convolution of two matrices.

## Syntax

    C = conv2(A, B)
    C = conv2(A, B, shape)
    C = conv2(u, v, A)

## Description

`shape` is `'full'` (the default), `'same'` for the central part the size of `A`, or `'valid'` for the part computed without padding.

## Example

```matlab
C = conv2(magic(3), ones(2), 'valid')
```

## See also

[conv](conv) · [fft2](fft2)

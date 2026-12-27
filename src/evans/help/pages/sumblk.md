# sumblk

A sum of signals, for connect.

## Syntax

    S = sumblk('e = r - y')

## Description

The formula names the output on the left and the signals added or subtracted on the right, as many as needed: `'v = u + d - n'`. The result is a gain with one input for each signal, in the order written, and those names. It has no sample time of its own, so it fits continuous and sampled blocks.

## Example

```matlab
S = sumblk('e = r - y - n');
S.D
S.InputName
```

## See also

[connect](connect) · [append](append) · [feedback](feedback)

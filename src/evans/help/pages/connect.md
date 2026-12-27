# connect

Wire a block diagram together from the names of its signals.

## Syntax

    T = connect(sys1, sys2, ..., inputs, outputs)
    T = connect(sys, Q, inputs, outputs)

## Description

Give every block names for its input and output, then list the blocks and the signals to keep. Signals with the same name are the same wire, so nothing else has to be said. Names are set with `G.InputName = 'u'` or, shorter, `G.u = 'u'` and `G.y = 'y'`. The sums come from [sumblk](sumblk). `inputs` and `outputs` are a name or a cell array of names.

The result is a state-space model. It keeps every state of the blocks, also the ones that cancel; [minreal](minreal) removes those.

The older form numbers the signals. `sys` holds all the blocks, from [append](append). Each row of `Q` is the number of an input followed by the outputs added to it, negative to subtract, with zeros to fill the row.

## Example

```matlab
G = tf(1, [1 1]);   G.u = 'u';  G.y = 'y';
C = pid(2, 1);      C.u = 'e';  C.y = 'u';
S = sumblk('e = r - y');
T = connect(G, C, S, 'r', {'y', 'u'});
step(T(1, 1))
```

## See also

[sumblk](sumblk) · [append](append) · [feedback](feedback) · [series](series) · [parallel](parallel) · [minreal](minreal)

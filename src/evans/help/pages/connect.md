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
motor = tf(4, [1 2 0]);     motor.u = 'volt';  motor.y = 'angle';
ctrl = pid(3, 0, 1, 0.05);  ctrl.u = 'err';    ctrl.y = 'volt';
gap = sumblk('err = goal - angle');
T = connect(motor, ctrl, gap, 'goal', {'angle', 'volt'});
step(T(1, 1))
```

## See also

[sumblk](sumblk) · [append](append) · [feedback](feedback) · [series](series) · [parallel](parallel) · [minreal](minreal)

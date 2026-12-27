# Build and run a block diagram

A closed loop on the Model workspace, from an empty page to a plot.

## Place and wire the blocks

Press Ctrl+2 for Model and choose File ▸ New for an empty diagram. Double-click the empty page, or just start typing, to add a block by name: a Step, a Sum, a Transfer Fcn and a Scope make a first loop. The palette on the left (Ctrl+B) has all of them to drag from.

Drag from the output of one block to the input of the next to wire them. To feed the output back, drag with Ctrl held from the wire to the second input of the Sum. Select a block to set its parameters in the side panel; the Sum needs `+-` for negative feedback, and the Transfer Fcn takes the coefficients of its numerator and denominator.

## Run it

Press Ctrl+R. Double-click the Scope to see its signals. The stop time and the solver are in the bar above the diagram.

## From a script

The same diagram can be built with commands, which is handy when you want to run it for several values.

```matlab
new_system('loop')
add_block('Step', 'loop/r')
add_block('Sum', 'loop/e', 'Signs', '+-')
add_block('TransferFcn', 'loop/G', 'Numerator', '4', 'Denominator', '[1 1.2 4]')
add_block('Scope', 'loop/y')
add_line('loop', 'r/1', 'e/1')
add_line('loop', 'e/1', 'G/1')
add_line('loop', 'G/1', 'y/1')
add_line('loop', 'G/1', 'e/2')
out = sim('loop', 'StopTime', '10');
```

## See also

[new_system](new_system) · [add_block](add_block) · [add_line](add_line) · [set_param](set_param) · [sim](sim) · [linearize](linearize)

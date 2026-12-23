# set_param

Change block parameters or a model's run settings.

## Syntax

    set_param('model/block', 'Parameter', value, ...)
    set_param('model', 'StopTime', '20')

## Description

`set_param('model/block', name, value)` sets a block parameter; several name-value pairs may follow. A value is a number, or text: text that is a number becomes that number, and other text is a workspace expression, evaluated when the model runs, exactly as if it had been typed in the block's dialog. Names are matched as [get_param](get_param) matches them, and [add_block](add_block) lists Simulink's own. The pairs of one call are applied together: if one is refused, none is. Wires stay on port numbers, so renaming a port keeps its wire and removing a port drops it. If the model is on the Model tab, the canvas redraws, and the change to the diagram is a step that Edit ▸ Undo takes back, as for `add_block`, `add_line` and their deletions.

On a model, `set_param` changes the run settings `StopTime`, `Solver`, `MaxStep` (or `FixedStep`), `RelTol` and `AbsTol`, which the Model tab's toolbar shows. `'auto'` puts a step or a tolerance back to its default. `StopTime` may be an expression such as `'T'` or `'2*pi'`, evaluated at each run.

`set_param('model/block', 'Name', 'new')` renames the block; its wires and signal names stay, and an open Scope follows. A name already in use, an empty one, and one with `.`, `/` or a line break are refused (Simulink takes `.` and an inner `/`). Text that refers to the old path, in a script or a workspace expression, is not rewritten.

A discrete block's `SampleTime` of `-1` is inherited from the discrete blocks that drive it.

`set_param('model', 'InitFcn', 'setup')` makes the script `setup.m` run before every run of the model, and `'PreLoadFcn'` makes it run when the model is opened (by [load_system](load_system), [open_system](open_system), or File > Open). Several scripts are separated by `;` and run in that order: `'params; gains'`. The scripts run in the base workspace, so the variables they set are what the blocks read. A script is looked for beside the model file, then in the current folder and on the path. Unlike Simulink, Evans runs script files here, not code: `set_param('m', 'InitFcn', 'Kp = 2;')` is refused; put the line in a `.m` file and name that. `''` clears the list. These are the same scripts as the Model tab's *Scripts…* dialog, and they are saved in the `.evx`.

An error in an `InitFcn` script stops [sim](sim) and says which script and line. A model opened from a file you did not save from Evans asks before running its scripts, in the app.

## Example

```matlab
new_system('loop');
add_block('Step', 'loop/r', 'StepTime', '0');
add_block('Gain', 'loop/K', 'Gain', 'Kp');
add_block('Transfer Fcn', 'loop/G', 'Denominator', '[1 1]');
add_block('Out1', 'loop/y');
add_line('loop', 'r/1', 'K/1');
add_line('loop', 'K/1', 'G/1');
add_line('loop', 'G/1', 'y/1');
set_param('loop/K', 'Gain', '3');
set_param('loop', 'StopTime', '8');
out = sim('loop');
out.yout(end)
```

## See also

[get_param](get_param) · [sim](sim)

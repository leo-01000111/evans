# add_block

Add a block to a model.

## Syntax

    add_block('library/path/Block', 'model/name')
    add_block('Block', 'model/name', 'Parameter', value, ...)

## Description

`add_block(source, 'model/name')` adds a block named `name`. The source is Simulink's library path (`'simulink/Math Operations/Gain'`) or just the block's name: only the last part is read, and Simulink's names (`'Transfer Fcn'`, `'Sine Wave'`, `'To Workspace'`, `'Out1'`) are mapped to Evans's blocks. Name-value pairs set its parameters, as [set_param](set_param) does; `'Position'`, `[left top right bottom]`, places it. Without one it goes to the right of the blocks already there.

`add_block('m/g', 'm/g2')` copies a block of a loaded model. `'MakeNameUnique', 'on'` numbers the name when it is taken.

A destination such as `'model/sub/name'` adds the block inside the subsystem `sub`. A Subsystem added this way starts empty, so add its ports yourself; Simulink's library block comes with `In1` wired to `Out1`.

Simulink's own parameter names work for the common blocks: Step `Time`, `Before`, `After`; Relay `OnSwitchValue`, `OffSwitchValue`, `OnOutputValue`, `OffOutputValue`; Rate Transition `OutPortSampleTime`; Sum `Inputs` with the `|` spacer (`'|+-'`); and the PID Controller's `N`, the derivative filter coefficient (Evans stores it as `Tf = 1/N`, so `get_param(..., 'Tf')` answers `1/N`). Also Dead Zone `LowerValue`, `UpperValue`; Backlash `BacklashWidth`; Compare To Constant `relop`, `const`; Repeating Sequence `rep_seq_t`, `rep_seq_y`; and Chirp `f1`, `f2` (in Hz; Evans's own `f_start`, `f_end` are rad/s) and `T`. Settings that only change a block's look (Sum `IconShape`, XY Graph `xmin` and the rest) are taken and ignored, and so is `SampleTime` -1, 0 or inf on Constant, Step, Sine Wave and Gain.

Port counts: Sum `Inputs` takes a number (`'3'`) or signs; Product `Inputs` a number or a string such as `'**/'` (with 1 or `'*'` the block multiplies the elements of its one input, with `'/'` it gives one over that product); Mux and Demux take a number or one width per port (`'[2 1]'`; a Mux does not check them). A Demux splits its input as evenly as it can, the first outputs getting the extra elements.

Random Number starts with Simulink's variance 1 and sample time 0.1. If a parameter is refused, the block is not added.

## Example

```matlab
new_system('m');
add_block('simulink/Sources/Sine Wave', 'm/s', 'Frequency', '2*pi');
add_block('simulink/Sinks/Out1', 'm/y');
add_line('m', 's/1', 'y/1');
out = sim('m', 1);
max(out.yout)
```

## See also

[add_line](add_line) · [delete_block](delete_block) · [new_system](new_system)

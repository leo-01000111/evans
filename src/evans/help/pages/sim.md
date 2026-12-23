# sim

Run a Simulink model and return its output: the times, the top-level Outports, and every To Workspace block.

## Syntax

    out = sim('model')
    out = sim('model', Tfinal)
    out = sim('model', 'StopTime', '20', 'Solver', 'ode15s')
    r = sim(model, Tfinal)

## Description

A Transport Delay much shorter than the stop time needs one solver restart per delay; past 200,000 of them the run is refused.

With a fixed-step solver (`ode1` to `ode5`) and a `'FixedStep'` (or `MaxStep`), the run takes exactly those steps and `tout` is `0:h:StopTime`, so `ode1` with `h = 0.25` gives Euler's answer, not a finer one.

`out = sim('model')` runs the model named `model`: the one on the Model tab if it has that name, one loaded with [load_system](load_system) or [new_system](new_system), or else `model.evx` (or the older `model.fmdl`) from the current folder or the path. It runs with the model's own settings (stop time, solver, step, tolerances), which the Model tab's toolbar shows and [set_param](set_param) changes. Name-value pairs override them for this run: `StopTime`, `Solver`, `MaxStep` (or `FixedStep`), `RelTol` and `AbsTol`. `'SaveOutput', 'off'` leaves `out.yout` out and `'SaveTime', 'off'` leaves out `out.tout`. A number after the name is the stop time. `[0 Tfinal]` is the same, and a longer vector `sim('model', 0:0.5:2)` gives the results at exactly those times (between the steps of a fixed-step solver they are interpolated). A run starts at t = 0, so another start time is refused.

Block parameters written as workspace variables or expressions, such as a Gain of `Kp` or a frequency of `2*pi*f`, are evaluated in the workspace when the model runs. A loop that sets `Kp` and calls `sim` is therefore a parameter sweep.

Before the run, `sim` runs the model's before-run scripts (its `InitFcn`; see [set_param](set_param)) in the base workspace. If one of them fails, or is not there, the run stops with the script's name and line.

A model from someone else that contains MATLAB code (expressions beyond arithmetic, code blocks, scripts) opens without running it. Evans asks before the first run, and does not ask again for models you saved or chose to trust.

`out` is a structure like Simulink's `SimulationOutput`, and `out.get('tout')`, `out.find('tout')` and `out.who` work on it. It has one row for each time: at a sample hit or a switch, the value after it (a scope still draws the step). `[t, x, y] = sim('model', Tfinal)` returns the times, the states and the Outports instead.

As in Simulink, a division by zero gives Inf or NaN, and so do the log and square root outside their domain (round-off below zero counts as zero). The run goes on and warns; it stops only when a state's derivative is Inf or NaN.

A vector parameter of a source, or a vector signal into a block with states, gives one channel per element.


- `out.tout`: the times, a column.
- `out.yout`: the top-level Outports' signals, one column each, in port order, when the model has any.
- one field per To Workspace block, named by its variable name and shaped by its save format: a matrix (`Array`), a struct with `time` and `signals.values` (`Structure With Time`), or a struct with `Time` and `Data` (`Timeseries`, which `plot` draws directly).

A run started with the Model tab's Run button leaves the same structure in the workspace as `out`.

`r = sim(model, Tfinal)`, given a model object rather than a name (the Model tab's model is in the workspace as `model`), returns the Python result instead: `r.t`, `r.trace('G')`, `r.signals`, `r.states` and `r.warnings`.

To get a transfer function out of the model instead of a time response, use [linearize](linearize).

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
for Kp = [1 4]
    out = sim('loop', 5);
    fprintf('Kp = %g: y(5) = %.4f\n', Kp, out.yout(end));
end
```

`sim('model', 0)` runs one sample at t = 0; a negative stop time is an error. A Pulse Generator's `PulseWidth` is a percent of the period, as in Simulink.

## See also

[new_system](new_system) · [set_param](set_param) · [get_param](get_param) · [linearize](linearize) · [lsim](lsim)

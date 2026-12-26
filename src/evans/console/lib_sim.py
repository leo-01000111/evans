"""
Simulink from the console.
==========================
``sim``, ``new_system``, ``load_system``, ``open_system``, ``save_system``,
``close_system``, ``get_param``, ``set_param``, ``add_block``,
``delete_block``, ``add_line``, ``delete_line``, ``find_system`` and ``gcs``,
in MATLAB's syntax, on Evans models.

A mixin of :class:`.matlab_runtime._Library`; see :mod:`.lib_system` for how
the mixins are imported.

Which model a name means
------------------------
A model is named as in Simulink, by its file name without the extension. A
name is looked up among the models already loaded, then as the model on the
Model tab, then as ``name.evx`` (or the older ``name.fmdl``) in the
current folder and on the path, which loads it. Block paths are ``model/block``, and ``model/sub/block``
inside a subsystem.

Parameters
----------
``get_param`` returns text, as MATLAB does, and ``set_param`` takes text or
numbers. A number stays a number; other text is a workspace expression,
evaluated when the model runs, exactly as typed in the block's dialog.
Parameter names are matched loosely: Evans's own (``gain``, ``num``),
the label (``Upper limit``), or Simulink's (``Gain``, ``Numerator``,
``UpperLimit``, ``SampleTime``).

What ``sim`` returns
--------------------
A structure like Simulink's ``SimulationOutput``: ``out.tout`` (a column of
times), ``out.yout`` (the top-level Outports' signals, one column each, when
there are any), and one field per To Workspace block in its save format.
``sim`` given a model *object* from the Python side returns the Python
result instead, as it always has.
"""

from __future__ import annotations

import copy
import dataclasses
import os
import re

import numpy as np

from ..sim.scripts import CALLBACKS, callback_text, set_callback
from . import matlab_runtime as _mr  # noqa: F401
from .matlab_runtime import Cell, MatlabError, Struct, _as_text, _nargout

#: Simulink's parameter names that are not Evans's name or label, by
#: normalised name. Each maps to the candidates tried, in order.
_ALIASES: dict[str, tuple[str, ...]] = {
    "numerator": ("num",),
    "denominator": ("den",),
    "p": ("Kp",),
    "i": ("Ki",),
    "d": ("Kd",),
    "n": ("Tf",),
    "upperlimit": ("upper",),
    "lowerlimit": ("lower",),
    "upperlimitsaturation": ("upper",),
    "lowerlimitsaturation": ("lower",),
    "upperlimitlimit": ("upper",),
    "uppersaturationlimit": ("upper",),
    "lowersaturationlimit": ("lower",),
    "gainval": ("gain",),
    "start": ("start", "start_time"),
    "criteria": ("condition",),
    "numinputports": ("n_inputs",),
    "sampletime": ("sample_time",),
    "initialcondition": ("x0",),
    "initialstate": ("x0",),
    "initialconditions": ("x0",),
    "variablename": ("name", "data"),
    "saveformat": ("format",),
    "steptime": ("step_time",),
    "time": ("step_time",),
    "onswitchvalue": ("on_point",),
    "offswitchvalue": ("off_point",),
    "onoutputvalue": ("on_value",),
    "offoutputvalue": ("off_value",),
    "outportsampletime": ("sample_time",),
    "before": ("initial",),
    "after": ("final",),
    "listofsigns": ("signs",),
    "inputs": ("signs", "n_inputs"),
    "outputs": ("n_outputs",),
    "numinputs": ("n_inputs",),
    "numberofinputs": ("n_inputs",),
    "operator": ("operation", "relop", "logicop", "function"),
    "function": ("function", "operation"),
    "expression": ("expr",),
    "expr": ("expr",),
    "deadzonestart": ("start",),
    "deadzoneend": ("end",),
    "risingslewlimit": ("rising",),
    "fallingslewlimit": ("falling",),
    "quantizationinterval": ("interval",),
    "deadtime": ("delay",),
    "delaytime": ("delay",),
    "timedelay": ("delay",),
    "initialoutput": ("x0", "initial"),
    "threshold": ("threshold",),
    "breakpointsfordimension1": ("x_table", "rows"),
    "breakpointsfordimension2": ("cols",),
    "breakpointsdata": ("x_table",),
    "inputvalues": ("x_table",),
    "outputvalues": ("y_table",),
    "table": ("y_table", "table"),
    "tabledata": ("y_table", "table"),
    "elements": ("index",),
    "indices": ("index",),
    "zeros": ("zeros",),
    "poles": ("poles",),
    "variable": ("data",),
    "data": ("data",),
    "outputafterfinalvalue": ("after",),
    "interpolatedata": ("interpolate",),
    "extrapmethod": ("extrapolation",),
    "port": ("order",),
    "portnumber": ("order",),
    "constantvalue": ("value",),
    "bias": ("bias",),
    "phase": ("phase",),
    "frequency": ("frequency",),
    "amplitude": ("amplitude",),
    "period": ("period",),
    "pulsewidth": ("duty",),
    "phasedelay": ("delay",),
    "seed": ("seed",),
    "datastorename": ("store",),
    "gototag": ("tag",),
    "tag": ("tag",),
}

#: Simulink's names that mean something on one block type only.
_TYPE_ALIASES: dict[tuple[str, str], str] = {
    ("DeadZone", "lowervalue"): "start",
    ("DeadZone", "uppervalue"): "end",
    ("Backlash", "backlashwidth"): "width",
    ("CompareToConstant", "relop"): "operator",
    ("CompareToConstant", "const"): "constant",
    ("RepeatingSequence", "repseqt"): "times",
    ("RepeatingSequence", "repseqy"): "values",
    ("Chirp", "f1"): "f_start",
    ("Chirp", "f2"): "f_end",
    ("Chirp", "t"): "sweep_time",
}

#: Settings that only change how Simulink draws a block: taken and ignored.
_LOOKS: set[tuple[str, str]] = {
    ("Sum", "iconshape"),
    *(("XYGraph", name) for name in ("xmin", "xmax", "ymin", "ymax")),
}

#: Simulink's library names for blocks whose Evans name differs (after
#: dropping spaces and case): what ``add_block`` accepts as a source.
_BLOCK_NAMES: dict[str, str] = {
    "transferfcn": "TransferFcn",
    "transferfunction": "TransferFcn",
    "statespace": "StateSpace",
    "zeropole": "ZeroPole",
    "pidcontroller": "PID",
    "discretepidcontroller": "DiscretePID",
    "discretetransferfcn": "DiscreteTF",
    "discretestatespace": "DiscreteSS",
    "zeroorderhold": "ZeroOrderHold",
    "sinewave": "Sine",
    "pulsegenerator": "Pulse",
    "bandlimitedwhitenoise": "Noise",
    "randomnumber": "Noise",
    "transportdelay": "TransportDelay",
    "1dlookuptable": "Lookup1D",
    "1-dlookuptable": "Lookup1D",
    "lookuptable": "Lookup1D",
    "2dlookuptable": "Lookup2D",
    "2-dlookuptable": "Lookup2D",
    "nlookuptable": "Lookup1D",
    "deadzone": "DeadZone",
    "ratelimiter": "RateLimiter",
    "coulombandviscousfriction": "CoulombFriction",
    "coulombviscousfriction": "CoulombFriction",
    "chirpsignal": "Chirp",
    "mathfunction": "MathFunction",
    "trigonometricfunction": "Trig",
    "minmax": "MinMax",
    "add": "Sum",
    "subtract": "Sum",
    "sumofelements": "Sum",
    "divide": "Product",
    "toworkspace": "ToWorkspace",
    "fromworkspace": "FromWorkspace",
    "stopsimulation": "StopSimulation",
    "in1": "Inport",
    "out1": "Outport",
    "subsystem": "Subsystem",
    "matlabfunction": "MATLABFunction",
    "fcn": "Fcn",
    "relationaloperator": "RelationalOperator",
    "logicaloperator": "LogicalOperator",
    "comparetoconstant": "CompareToConstant",
    "comparetozero": "CompareToZero",
    "bitwiseoperator": "BitwiseOperator",
    "discretetimeintegrator": "DiscreteIntegrator",
    "discretefirfilter": "DiscreteFIR",
    "discretefilter": "DiscreteFilter",
    "repeatingsequence": "RepeatingSequence",
    "signalbuilder": "SignalBuilder",
    "counterlimited": "Counter",
    "counterfreerunning": "Counter",
    "datastoreread": "DataStoreRead",
    "datastorewrite": "DataStoreWrite",
    "datastorememory": "DataStoreMemory",
    "xygraph": "XYGraph",
    "prelookup": "Prelookup",
    "enable": "Enable",
    "trigger": "Trigger",
    "goto": "Goto",
    "from": "From",
    "ifactionsubsystem": "Subsystem",
    "enabledsubsystem": "Subsystem",
    "triggeredsubsystem": "Subsystem",
}

#: Simulink's blocks that are one of Evans's with a setting of their own.
_BLOCK_SETTINGS: dict[str, dict] = {
    "subtract": {"signs": "+-"},
    "divide": {"operation": "/"},
    "randomnumber": {"variance": 1.0, "sample_time": 0.1},
}

#: Simulink's names for a choice, by block type and parameter, without
#: spaces and in lower case.
_CHOICE_NAMES: dict[tuple[str, str], dict[str, str]] = {
    ("Product", "operation"): {"**": "*", "2": "*", "*/": "/"},
    ("MathFunction", "function"): {"magnitude^2": "square"},
    ("Switch", "condition"): {"u2>=threshold": ">=", "u2>threshold": ">",
                              "u2~=0": "~=0"},
    ("DiscreteIntegrator", "method"): {
        "integration:forwardeuler": "Forward Euler",
        "integration:backwardeuler": "Backward Euler",
        "integration:trapezoidal": "Trapezoidal"},
}


def _choice(block, spec, value: str) -> str:
    """The choice ``value`` names, or a MatlabError listing them."""
    def bare(text: str) -> str:
        return text.replace(" ", "").lower()

    key = bare(value)
    for choice in spec.choices:
        if bare(str(choice)) == key:
            return choice
    named = _CHOICE_NAMES.get((block.type_name, spec.name), {})
    if key in named:
        return named[key]
    valid = ", ".join(f"'{c}'" for c in spec.choices)
    raise MatlabError(
        f"{block.type_name} block '{block.block_id}': '{value}' is not a "
        f"value of {spec.name}. It can be {valid}.")


#: Run settings ``get_param`` and ``set_param`` accept on a model, with the
#: setting each one is stored as.
_SETTINGS = {
    "stoptime": "StopTime",
    "solver": "Solver",
    "solvername": "Solver",
    "maxstep": "MaxStep",
    "fixedstep": "MaxStep",
    "reltol": "RelTol",
    "abstol": "AbsTol",
}


class SimulationOutput(Struct):
    """What ``sim`` returns: a struct that also answers ``out.get('tout')``."""

    def get(self, name=None, *default):
        if name is None:
            return self.who()
        key = _as_text(name)
        if key in self:
            return self[key]
        if default:                        # dict.get, for Evans's own code
            return default[0]
        raise MatlabError(f"The simulation output has no variable '{key}'.")

    find = get

    def who(self):
        return Cell(sorted(self), rows=max(len(self), 1))


class SimulinkLibrary:
    """The Simulink commands; see the module docstring."""

    # ── running ─────────────────────────────────────────────────

    @_nargout
    def f_sim(self, model, *args, nargout=1):
        from ..sim.compile import CompileError
        from ..sim.model import ModelError, SimModel
        from ..sim.solver import SimulationError, simulate
        from ..sim.workspace import WorkspaceError

        legacy = isinstance(model, SimModel)
        target = model if legacy else self._model(model)
        self._refuse_while_running("sim")
        settings = dict(target.settings)
        rest = list(args)
        output_times = None
        if rest and not isinstance(rest[0], str) \
                and not isinstance(rest[0], dict):
            span = np.asarray(rest.pop(0), dtype=float).reshape(-1)
            if span.size > 1:              # [start stop] or output times
                if span[0] != 0:
                    raise MatlabError("sim: Evans runs start at t = 0.")
                if np.any(np.diff(span) <= 0) or not np.all(
                        np.isfinite(span)):
                    raise MatlabError("sim: the time vector must increase.")
                if span.size > 2:
                    output_times = span
            if span.size:
                settings["StopTime"] = float(span[-1])
        pairs: list = []
        for item in rest:
            if isinstance(item, dict):
                pairs += [x for kv in item.items() for x in kv]
            else:
                pairs.append(item)
        if len(pairs) % 2:
            raise MatlabError("sim: options come in name-value pairs.")
        saves = {"saveoutput": True, "savetime": True}
        own_stop = False
        for name, value in zip(pairs[::2], pairs[1::2], strict=False):
            key = _norm(_as_text(name))
            if key == "starttime":
                if _number(value) != 0:
                    raise MatlabError("sim: Evans runs start at t = 0.")
                continue
            if key in ("saveoutput", "savetime"):
                saves[key] = _as_text(value).lower() != "off"
                continue
            if key in ("srcworkspace", "returnworkspaceoutputs",
                       "savestate"):
                continue
            if key not in _SETTINGS:
                raise MatlabError(f"sim: unknown option '{_as_text(name)}'.")
            setting = _SETTINGS[key]
            settings[setting] = _setting_value(setting, value)
            # This stop time is the caller's own text, not the model's.
            own_stop = own_stop or setting == "StopTime"

        def tick(_fraction: float) -> None:
            from .lib_system import _stop_requested
            if _stop_requested(self.rt):
                raise SimulationError("stopped")

        # InitFcn: the model's before-run scripts set up what it reads.
        from ..sim.scripts import BEFORE_RUN
        self._run_model_scripts(target, BEFORE_RUN, "sim")
        self._check_trust(target, "sim")

        from ..sim.workspace import stop_time
        evaluate = self._evaluator(target)
        step = float(settings.get("MaxStep") or 0.0)
        try:
            result = simulate(
                target, t_end=stop_time(settings["StopTime"],
                                        self.rt.evaluate if own_stop
                                        else evaluate),
                solver=str(settings["Solver"]),
                max_step=step if step > 0 else None,
                rtol=float(settings["RelTol"]),
                atol=float(settings["AbsTol"]),
                progress=tick, evaluate=evaluate,
                output_times=output_times)
            if output_times is not None:
                result = _sampled(result, output_times)
        except (SimulationError, CompileError, ModelError,
                WorkspaceError) as exc:
            raise MatlabError(f"sim: {exc}") from None
        if legacy:
            return result
        for note in result.warnings:
            if note.startswith("Inf or NaN"):
                print(f"Warning: sim: {note}.")
        out = simulation_output(result)
        if nargout > 1:                    # [t, x, y] = sim(...)
            if nargout > 3:
                raise MatlabError("sim: too many output arguments.")
            t = out["tout"]
            states = np.asarray(result.states, dtype=float)
            x = states[_last_of_each_time(result.t)]
            y = out.get("yout", np.zeros((t.shape[0], 0)))
            return (t, x, y)[:nargout]
        if not saves["saveoutput"]:
            out.pop("yout", None)          # 'SaveOutput', 'off'
        if not saves["savetime"]:
            out.pop("tout", None)
        return out

    def f_linearize(self, model, *args, **kwargs):
        """``linearize('model', 'in', 'out')``: a model by name, too."""
        from ..sim.linearize import LinearizationError
        from . import api
        if len(args) < 2:
            raise MatlabError(
                "linearize: Evans needs the model, an input block and an "
                "output block: linearize('model', 'model/In', 'model/Out').")
        target = self._model(model)
        self._check_trust(target, "linearize")
        # As a run: InitFcn first, and workspace names read from here.
        from ..sim.scripts import BEFORE_RUN
        self._run_model_scripts(target, BEFORE_RUN, "linearize")
        self._check_trust(target, "linearize")
        evaluate = self._evaluator(target)
        target, args = _analysis_ports(target, args)
        from ..sim.compile import CompileError
        from ..sim.workspace import WorkspaceError
        try:
            return api.linearize(target, *args, evaluate=evaluate, **kwargs)
        except (CompileError, WorkspaceError) as exc:
            raise MatlabError(f"linearize: {exc}") from None
        except LinearizationError as exc:
            raise MatlabError(str(exc)) from None

    # ── models ──────────────────────────────────────────────────

    def f_new_system(self, name=None, *_):
        from ..sim.model import SimModel
        name = _as_text(name) if name is not None else "untitled"
        if name in self.rt.models:
            raise MatlabError(f"A model named '{name}' is already loaded.")
        model = self.rt.models[name] = SimModel(name)
        bridge = self._bridge()
        self.rt.new_model = (model, bridge.model() if bridge else None)
        return name

    @_nargout
    def f_load_system(self, name, nargout=0):
        model = self._model(name)
        return model.name if nargout else None

    @_nargout
    def f_open_system(self, name, *_, nargout=0):
        model = self._model(name)
        self._refuse_while_running("open_system", model)
        bridge = self._bridge()
        if bridge is not None:
            bridge.show(model)
        return model.name if nargout else None

    def f_close_system(self, name=None, *_):
        if name is None:
            self.rt.models.clear()
            return None
        from ..sim.model import is_model_file
        model_name = _as_text(name).split("/")[0]
        if is_model_file(model_name):
            model_name = os.path.splitext(os.path.basename(model_name))[0]
        self.rt.models.pop(model_name, None)
        return None

    f_bdclose = f_close_system

    @_nargout
    def f_save_system(self, name=None, path=None, *_, nargout=0):
        from ..sim.model import SUFFIX, is_model_file
        model = self._model(name) if name is not None else self._current()
        target = self.rt.resolve(_as_text(path)) if path is not None \
            else os.path.join(self.rt.folder, f"{model.name}{SUFFIX}")
        # A .fmdl asked for by name is written as .fmdl, for an older Evans.
        if not is_model_file(target):
            target += SUFFIX
        old = model.name
        bridge = self._bridge()
        own = getattr(bridge, "is_own", lambda _m: False)(model)
        model.save(target)
        if own:
            bridge.saved(model)
        getattr(bridge, "written", lambda *_: None)(model, target)
        self.rt.models.pop(old, None)
        self.rt.models[model.name] = model
        return target if nargout else None

    @_nargout
    def f_gcs(self, nargout=1):
        return self._current().name

    f_bdroot = f_gcs

    @_nargout
    def f_find_system(self, name=None, *args, nargout=1):
        model = self._model(name) if name is not None else self._current()
        pairs = [a for a in args if not (isinstance(a, str) and a.lower() in (
            "searchdepth", "lookundermasks", "followlinks"))]
        wanted: dict[str, str] = {}
        for key, value in zip(pairs[::2], pairs[1::2], strict=False):
            if isinstance(key, str) and _norm(key) == "blocktype":
                wanted["type"] = _block_type(_as_text(value))
            elif isinstance(key, str) and _norm(key) == "name":
                wanted["name"] = _as_text(value)
            elif isinstance(key, str) and _norm(key) == "type":
                kind = _norm(_as_text(value))
                if kind not in ("block", "blockdiagram"):
                    raise MatlabError(
                        f"find_system: Evans finds objects of Type 'block' "
                        f"and 'block_diagram', not '{_as_text(value)}'.")
                wanted["kind"] = kind
        paths = [model.name]
        if wanted.get("kind") == "blockdiagram":
            return Cell(paths, rows=1)
        for path, block in _walk(model, model.name):
            if "type" in wanted and block.type_name != wanted["type"]:
                continue
            if "name" in wanted and block.block_id != wanted["name"]:
                continue
            paths.append(path)
        if wanted:
            paths = paths[1:]
        return Cell(paths, rows=len(paths))

    # ── parameters ──────────────────────────────────────────────

    @_nargout
    def f_get_param(self, obj, name, nargout=1):
        key = _norm(_as_text(name))
        model, parts = self._split(obj)
        if not parts:
            if key in _SETTINGS:
                return _param_text(model.settings[_SETTINGS[key]])
            if key == "name":
                return model.name
            if key in CALLBACKS:
                return callback_text(model.scripts, CALLBACKS[key])
            if key in ("blocks", "objectparameters"):
                return Cell([b.block_id for b in model], rows=len(model))
            raise MatlabError(
                f"get_param: a model has no parameter '{_as_text(name)}'. "
                f"Evans models have StopTime, Solver, MaxStep, RelTol, "
                f"AbsTol, PreLoadFcn and InitFcn.")
        block = _block_at(model, parts)
        if key == "blocktype":
            return block.type_name
        if key == "name":
            return block.block_id
        if key == "parent":
            return "/".join([model.name, *parts[:-1]])
        if key == "dialogparameters":
            return Struct({spec.name: Struct() for spec in block.params_spec
                           if spec.kind != "model"})
        if key == "position":
            place = _placement(model, parts)
            return np.array([[place.x - 55, place.y - 30,
                              place.x + 55, place.y + 30]])
        param = _param_name(block, name)
        if param == "n_outputs" and block.params.get("widths"):
            return block.params["widths"]
        if block.type_name == "Product" and param == "signs" \
                and not block.params["signs"]:
            param = "operation"
        if block.type_name == "Chirp" and key in ("f1", "f2"):
            hertz = float(block.params[param]) / (2 * np.pi)
            return _param_text(float(f"{hertz:.15g}"))
        if _is_filter_coefficient(name, param):     # N is 1/Tf
            tf = float(block.raw_params()[param])
            return _param_text(1.0 / tf if tf else float("inf"))
        if _is_pulse_width(name, param):            # percent of the period
            return _param_text(_number(block.raw_params()[param]) * 100.0)
        return _param_text(block.raw_params()[param])

    def f_set_param(self, obj, *args):
        if len(args) % 2:
            raise MatlabError("set_param: parameters come in name-value "
                              "pairs.")
        from ..sim.block import BlockError
        model, parts = self._split(obj)
        self._refuse_while_running("set_param", model)
        if not parts:
            for name, value in zip(args[::2], args[1::2], strict=False):
                key = _norm(_as_text(name))
                if key == "simulationcommand":
                    raise MatlabError("set_param: run a model with sim.")
                if key in CALLBACKS:
                    try:
                        set_callback(model.scripts, CALLBACKS[key],
                                     _as_text(value))
                    except ValueError as exc:
                        raise MatlabError(f"set_param: {exc}") from None
                    continue
                if key not in _SETTINGS:
                    raise MatlabError(
                        f"set_param: a model has no parameter "
                        f"'{_as_text(name)}'.")
                setting = _SETTINGS[key]
                model.settings[setting] = _setting_value(setting, value)
            self._changed(model)
            return None

        self._will_change(model)
        new_name = next((_as_text(v) for k, v in zip(
            args[::2], args[1::2], strict=False)
            if _norm(_as_text(k)) == "name"), None)

        def apply(system, block):
            values = {}
            try:
                for name, value in zip(args[::2], args[1::2], strict=False):
                    if _norm(_as_text(name)) in ("position", "name"):
                        continue                    # done outside
                    values.update(_block_settings(block, name, value))
                system.set_params(block.block_id, values)
            except (BlockError, ValueError, TypeError) as exc:
                raise MatlabError(
                    f"set_param: {'/'.join([model.name, *parts])}: "
                    f"{exc}") from None
        position = next((v for k, v in zip(args[::2], args[1::2], strict=False)
                         if _norm(_as_text(k)) == "position"), None)
        # A refused name must leave the other parameters alone too.
        if new_name is not None:
            _rename_check(model, parts, new_name)
        _edit_block(model, parts, apply, position)
        if new_name is not None:
            _rename_block(model, parts, new_name)
        self._changed(model)
        if new_name is not None and new_name != parts[-1]:
            bridge = self._bridge()
            getattr(bridge, "renamed", lambda *_: None)(
                model, "/".join(parts), "/".join([*parts[:-1], new_name]))
        return None

    # ── building models ─────────────────────────────────────────

    @_nargout
    def f_add_block(self, source, dest, *args, nargout=0):
        from ..sim.block import BlockError
        from ..sim.model import ModelError
        original = self._block_to_copy(_as_text(source))
        type_name = original.type_name if original is not None \
            else _block_type(_as_text(source).split("/")[-1])
        model, parts = self._split(dest)
        self._refuse_while_running("add_block", model)
        self._will_change(model)
        if not parts:
            raise MatlabError("add_block: the destination is model/name.")
        if len(args) % 2:
            raise MatlabError("add_block: parameters come in name-value "
                              "pairs.")
        name = parts[-1]
        unique = False
        kept = []
        for key, value in zip(args[::2], args[1::2], strict=False):
            if _norm(_as_text(key)) == "makenameunique":
                unique = _as_text(value).lower() == "on"
            else:
                kept += [key, value]
        args = kept

        def add(target):
            nonlocal name
            if unique and name in target.blocks:
                base, k = name, 1
                while f"{base}{k}" in target.blocks:
                    k += 1
                name = parts[-1] = f"{base}{k}"
            if name in target.blocks:
                raise MatlabError(f"add_block: '{name}' already exists.")
            x, y = _free_spot(target)
            try:
                block = target.add(
                    type_name, name, x=x, y=y,
                    **({} if original is None
                       else copy.deepcopy(original.raw_params())))
            except (BlockError, ModelError) as exc:
                raise MatlabError(f"add_block: {exc}") from None
            target.number_port(name)
            source_key = _norm(_as_text(source).split("/")[-1])
            values = {} if original is not None else {
                **block.new_params, **_BLOCK_SETTINGS.get(source_key, {})}
            try:
                for key, value in zip(args[::2], args[1::2], strict=False):
                    if _norm(_as_text(key)) == "position":
                        target.move(name, *_centre(value))
                        continue
                    try:
                        values.update(_block_settings(block, key, value))
                    except (BlockError, ValueError, TypeError) as exc:
                        raise MatlabError(
                            f"add_block: {name}: {exc}") from None
                try:
                    target.set_params(name, values)
                except (BlockError, ValueError, TypeError) as exc:
                    raise MatlabError(f"add_block: {name}: {exc}") from None
            except Exception:
                target.remove(name)         # no half-built block is left
                raise
        _in_parent(model, parts, add)
        self._changed(model)
        return "/".join([model.name, *parts]) if nargout else None

    def _block_to_copy(self, source: str):
        """The block ``model/name`` of a loaded model that ``add_block`` was
        given to copy, or None for a library block."""
        head, _, rest = source.partition("/")
        model = self.rt.models.get(head)
        if model is None or not rest:
            return None
        try:
            block = _block_at(model, rest.split("/"))
        except MatlabError:
            return None
        # The copy carries its expressions into another model.
        self._check_trust(model, "add_block")
        return block

    def f_delete_block(self, path):
        from ..sim.model import ModelError
        model, parts = self._split(path)
        self._refuse_while_running("delete_block", model)
        self._will_change(model)
        if not parts:
            raise MatlabError("delete_block: name a block, model/name.")

        def remove(target):
            try:
                target.remove(parts[-1])
            except ModelError as exc:
                raise MatlabError(f"delete_block: {exc}") from None
        _in_parent(model, parts, remove)
        self._changed(model)

    def f_add_line(self, system, src, dst, *_):
        from ..sim.model import ModelError
        model, parts = self._split(system)
        self._refuse_while_running("add_line", model)
        self._will_change(model)

        def wire(target):
            a = _port_spec(target, _as_text(src), output=True)
            b = _port_spec(target, _as_text(dst), output=False)
            try:
                target.connect(a, b)
            except ModelError as exc:
                raise MatlabError(f"add_line: {exc}") from None
        _in_system(model, parts, wire)
        self._changed(model)

    def f_delete_line(self, system, src, dst=None, *_):
        model, parts = self._split(system)
        self._refuse_while_running("delete_line", model)
        self._will_change(model)

        def unwire(target):
            b = None
            if dst is not None:
                b = _port_spec(target, _as_text(dst), output=False)
            a = _port_spec(target, _as_text(src), output=True)
            for conn in target.connections:
                if f"{conn.src}" == a and (b is None or f"{conn.dst}" == b):
                    target.disconnect(conn)
                    return
            raise MatlabError(f"delete_line: no line from {_as_text(src)}.")
        _in_system(model, parts, unwire)
        self._changed(model)

    # ── helpers ─────────────────────────────────────────────────

    def _refuse_while_running(self, who: str, model=None) -> None:
        """
        A run on the Model tab locks its model (R6d). ``sim`` is refused
        whatever model it names (one run at a time); an edit only when it
        is of the model the tab shows.
        """
        bridge = self._bridge()
        if bridge is None or not getattr(bridge, "running", False):
            return
        if model is not None and model is not bridge.model():
            return
        what = "start another run" if who == "sim" else "change the model"
        raise MatlabError(
            f"{who}: a simulation is running on the Model tab, so Evans "
            f"cannot {what}. Wait for it to finish, or press Stop.")

    def _bridge(self):
        return getattr(self.rt.host, "simulink", None) \
            if self.rt.host is not None else None

    def _current(self):
        """The model on the Model tab, else the last one loaded."""
        bridge = self._bridge()
        if bridge is not None:
            return bridge.model()
        if self.rt.models:
            return list(self.rt.models.values())[-1]
        raise MatlabError("No model is loaded; use load_system or "
                          "new_system first.")

    def _model(self, name):
        """A model by name (or path, or file name), loading it if need be."""
        from ..sim.model import (
            LEGACY_SUFFIX,
            SUFFIX,
            SimModel,
            find_model_file,
            is_model_file,
        )
        if isinstance(name, SimModel):
            return name
        text = _as_text(name).strip()
        if not text:
            raise MatlabError("A model name is empty.")
        head = text.replace("\\", "/")
        if is_model_file(head):
            path = self.rt.resolve(head)
            stem = os.path.splitext(os.path.basename(path))[0]
            if stem in self.rt.models:
                return self.rt.models[stem]
            return self._load(path)
        head = head.split("/")[0]
        # The model on screen first: it is the live one, and a copy loaded
        # earlier under the same name would be edited behind its back.
        bridge = self._bridge()
        if bridge is not None and bridge.model().name == head:
            # But not over one new_system made while that one was showing.
            made, over = getattr(self.rt, "new_model", (None, None))
            if (made is not None and over is bridge.model()
                    and self.rt.models.get(head) is made):
                return made
            return bridge.model()
        if head in self.rt.models:
            return self.rt.models[head]
        folders = [self.rt.folder, *self.rt.path]
        project = getattr(self.rt, "project_root", None)
        if project:
            # A project keeps its block diagrams in models/ (Phase 8, R7).
            folders.append(os.path.join(project, "models"))
        for folder in folders:
            path = find_model_file(folder, head)
            if path is not None:
                return self._load(str(path))
        where = ("the current folder, on the path or in the project's "
                 "models folder" if project else
                 "the current folder or on the path")
        raise MatlabError(
            f"'{head}' is not loaded, and there is no {head}{SUFFIX} "
            f"(or {head}{LEGACY_SUFFIX}) in {where}.")

    def _load(self, path: str):
        from ..sim.model import ModelError, SimModel
        try:
            model = SimModel.load(path)
        except (ModelError, OSError, ValueError) as exc:
            raise MatlabError(f"Cannot load {path}: {exc}") from None
        self.rt.models[model.name] = model
        for note in model.load_warnings:
            print(f"Warning: {model.name}: {note}.")
        # PreLoadFcn: the model's on-open scripts.
        from ..sim.scripts import ON_OPEN
        self._run_model_scripts(model, ON_OPEN, "load_system")
        return model

    def _check_trust(self, model, who: str) -> None:
        """With the app around, a model from someone else that contains
        MATLAB code asks before it is compiled, as the Model tab does."""
        allowed = getattr(self._bridge(), "code_allowed", None)
        if allowed is not None and not allowed(model):
            raise MatlabError(f"{who}: the model contains MATLAB code and is "
                              "not trusted, so it was not run.")

    def _evaluator(self, model):
        """What reads ``model``'s expressions: this workspace, or built-in
        names only for one the app does not trust."""
        from ..sim.workspace import plain_evaluate
        trusted = getattr(self._bridge(), "is_trusted", None)
        return (self.rt.evaluate if trusted is None or trusted(model)
                else plain_evaluate)

    def _run_model_scripts(self, model, when: str, who: str) -> None:
        """
        Run ``model``'s scripts due ``when`` in the base workspace, as the
        Model tab does. On open, a missing or failing script is reported and
        loading goes on; before a run, either stops ``sim``. With the app
        around, an untrusted model's scripts ask first.
        """
        from ..sim.scripts import BEFORE_RUN, ScriptError, due, run_scripts
        if not due(model.scripts, when):
            return
        bridge = self._bridge()
        allowed = getattr(bridge, "scripts_allowed", None)
        if allowed is not None and not allowed(model, when):
            if when == BEFORE_RUN:
                raise MatlabError(
                    f"{who}: the model's scripts were not run (the model is "
                    f"not trusted), so the run stopped.")
            print(f"{model.name}: its scripts on open did not run (the "
                  f"model is not trusted).")
            return

        def run_one(path, script):
            fn = self.rt._file_function(path.stem, str(path))
            try:
                fn()
            except Exception as exc:                       # noqa: BLE001
                line = _script_line(exc, self.rt, path.stem)
                message = str(exc) or type(exc).__name__
                if when != BEFORE_RUN:
                    where = f", line {line}" if line else ""
                    print(f"Error in model script {script.name}{where}: "
                          f"{message}")
                return message, line
            return None

        try:
            run_scripts(model.scripts, when, run_one, model_path=model.path,
                        search=[self.rt.folder, *self.rt.path], warn=print)
        except ScriptError as exc:
            text = str(exc).rstrip(".")
            raise MatlabError(f"{who}: {text}. The run stopped.") from None

    def _split(self, obj):
        """``(model, [block, …])`` from a path such as ``'m/sub/Gain1'``."""
        from ..sim.model import SimModel, is_model_file
        if isinstance(obj, SimModel):
            return obj, []
        text = _as_text(obj).replace("\\", "/").strip("/")
        if is_model_file(text):
            return self._model(text), []
        head, *parts = text.split("/")
        return self._model(head), parts

    def _will_change(self, model) -> None:
        """Tell the Model tab before a diagram is edited."""
        bridge = self._bridge()
        if bridge is not None:
            bridge.will_change(model)

    def _changed(self, model) -> None:
        """Tell the Model tab, when the model edited is the one it shows."""
        bridge = self._bridge()
        if bridge is not None:
            bridge.changed(model)


# ──────────────────────────────────────────────────────────────
#  The output of a run
# ──────────────────────────────────────────────────────────────

def simulation_output(result) -> Struct:
    """
    A run as Simulink's ``SimulationOutput``: ``tout``, ``yout`` and one
    field per To Workspace block, each in its block's save format.

    One row for each time. A run logs two samples at a sample hit or a switch,
    before and after, so that a scope draws the step; here only the value
    after it is kept, as in Simulink.
    """
    keep = _last_of_each_time(result.t)
    t = np.asarray(result.t, dtype=float).reshape(-1)[keep].reshape(-1, 1)
    out = SimulationOutput()
    out["tout"] = t
    if result.outputs:
        out["yout"] = np.hstack([result.signals[name][keep]
                                 for name in result.outputs])
    for name, values in result.workspace.items():
        out[name] = _saved(name, np.asarray(values)[keep], t,
                           result.formats.get(name, "Array"))
    return out


def _sampled(result, times):
    """A run's result at ``times`` only (those it reached)."""
    keep = _last_of_each_time(result.t)
    t = np.asarray(result.t, dtype=float).reshape(-1)[keep]
    times = times[times <= t[-1] + 1e-9 * max(1.0, abs(t[-1]))]

    def at(values):
        values = np.asarray(values, dtype=float)[keep]
        if not values.shape[1]:
            return np.zeros((times.size, 0))
        return np.column_stack([np.interp(times, t, column)
                                for column in values.T])

    return dataclasses.replace(
        result, t=times, states=at(result.states),
        signals={k: at(v) for k, v in result.signals.items()},
        workspace={k: at(v) for k, v in result.workspace.items()})


def _last_of_each_time(times) -> np.ndarray:
    """A mask keeping the last sample of each time."""
    times = np.asarray(times, dtype=float).reshape(-1)
    if not times.size:
        return np.zeros(0, dtype=bool)
    return np.append(times[1:] != times[:-1], True)


def _saved(name: str, values, t, fmt: str):
    values = np.asarray(values, dtype=float)
    if fmt == "Timeseries":
        return Struct(Name=name, Time=t.copy(), Data=values)
    if fmt == "Structure With Time":
        return Struct(time=t.copy(), signals=Struct(
            values=values, dimensions=float(values.shape[1]), label=""),
            blockName=name)
    return values


# ──────────────────────────────────────────────────────────────
#  Names, paths and values
# ──────────────────────────────────────────────────────────────

def _script_line(exc: BaseException, rt, stem: str) -> int | None:
    """The line of model script ``stem`` that ``exc`` came from, if known."""
    from .interpreter import _matlab_frames
    frames = _matlab_frames(exc, {}, rt, [])
    lines = [line for label, line, _text in frames if label == stem]
    return lines[-1] if lines else None


def _analysis_ports(model, args: tuple):
    """
    ``linearize``'s two ports as the engine takes them: the ``model/`` in
    front of a block's path dropped, a top-level Inport made a point that can
    be perturbed, and a top-level Outport read as the signal driving it.
    """
    from ..sim.model import PortRef
    args = list(args)
    for i in (0, 1):
        if not isinstance(args[i], str):
            continue
        text = str(args[i])
        if text.startswith(f"{model.name}/") and text not in model.blocks:
            text = text[len(model.name) + 1:]
        args[i] = text
    inports = [b.block_id for b in model if b.type_name == "Inport"]
    named = {a.partition(".")[0] for a in args[:2] if isinstance(a, str)}
    outport = args[1] if isinstance(args[1], str) else ""
    if outport in model.blocks and model.block(outport).type_name == "Outport":
        port = model.block(outport).inputs[0]
        wire = model.connection_into(PortRef(outport, port))
        if wire is None:
            raise MatlabError(f"linearize: nothing drives '{outport}'.")
        args[1] = str(wire.src)
    if inports:
        copy = type(model).from_dict(model.to_dict())
        for bid in inports:
            fed = [c for c in copy.connections if c.src.block == bid]
            copy.remove(bid)
            # A gain of one fed by zero: its input is the perturbation point.
            zero = f"{bid}__zero"
            copy.add("Constant", zero, value=0.0)
            copy.add("Gain", bid, gain=1.0)
            copy.connect(zero, bid)
            for c in fed:
                copy.connect(f"{bid}.out", str(c.dst))
        if args[0] in named and args[0] in inports:
            args[0] = f"{args[0]}.in"
        model = copy
    return model, tuple(args)


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", str(text).lower())


def _setting_value(setting: str, value):
    """A run setting as the model keeps it: ``'auto'`` is the default, and a
    stop time may stay an expression, evaluated at each run."""
    if setting == "Solver":
        return _as_text(value)
    if isinstance(value, str):
        text = value.strip()
        if setting != "StopTime" and text.lower() == "auto":
            from ..sim.model import DEFAULT_SETTINGS
            return DEFAULT_SETTINGS[setting]
        if setting == "StopTime":
            try:
                return float(text)
            except ValueError:
                return text
    return _number(value)


def _number(value) -> float:
    if isinstance(value, str):
        try:
            return float(value)
        except ValueError:
            raise MatlabError(f"'{value}' is not a number.") from None
    return float(np.asarray(value, dtype=float).reshape(-1)[0])


def _block_type(name: str) -> str:
    """An Evans block type from Evans's or Simulink's name for it."""
    from ..sim.block import block_types
    types = block_types()
    if name in types:
        return name
    key = _norm(name)
    for type_name in types:
        if _norm(type_name) == key:
            return type_name
    if key in _BLOCK_NAMES and _BLOCK_NAMES[key] in types:
        return _BLOCK_NAMES[key]
    raise MatlabError(
        f"There is no block '{name}' in Evans's library. Its blocks are: "
        f"{', '.join(sorted(types))}.")


def _param_name(block, name) -> str:
    """The block's parameter that ``name`` means, or a MatlabError."""
    text = _as_text(name)
    key = _norm(text)
    specs = [s for s in block.params_spec if s.kind != "model"]
    for spec in specs:
        if spec.name == text:
            return spec.name
    for spec in specs:
        if _norm(spec.name) == key:
            return spec.name
    for spec in specs:
        if _norm(spec.label) == key:
            return spec.name
    names = {s.name for s in specs}
    own = _TYPE_ALIASES.get((block.type_name, key))
    if own:
        return own
    if key == "inputs" and block.type_name == "Product":
        return "signs"
    for candidate in _ALIASES.get(key, ()):
        if candidate in names:
            return candidate
    if key == "n" and block.type_name == "DiscretePID":
        raise MatlabError(
            f"Discrete PID block '{block.block_id}' has no derivative filter, "
            f"so no coefficient N: its derivative is the difference over one "
            f"sample.")
    raise MatlabError(
        f"{block.type_name} block '{block.block_id}' has no parameter "
        f"'{text}'. Its parameters are: "
        f"{', '.join(s.name for s in specs) or '(none)'}.")


#: Blocks whose output is continuous or constant whatever Simulink's
#: ``SampleTime`` says, as long as it is -1, 0 or inf.
_UNSAMPLED = ("Constant", "Step", "Sine", "Gain")


def _block_settings(block, name, value) -> dict:
    """The parameters that setting ``name`` to ``value`` changes."""
    key = _norm(_as_text(name))
    kind = block.type_name
    if (kind, key) in _LOOKS:
        return {}
    if key == "sampletime" and kind in _UNSAMPLED:
        ts = _number(value)
        if ts not in (-1.0, 0.0, float("inf")):
            raise MatlabError(
                f"{kind} block '{block.block_id}' is not sampled in Evans: "
                f"SampleTime can be -1, 0 or inf. Put a Zero-Order Hold "
                f"after it to sample it.")
        return {}
    param = _param_name(block, name)
    if kind == "Product":
        text = value.strip() if isinstance(value, str) \
            else f"{_number(value):g}"
        if param == "operation":
            return {"operation": _param_value(block, param, value),
                    "signs": ""}
        if text in ("2", "**"):
            return {"operation": "*", "signs": ""}
        if text == "*/":
            return {"operation": "/", "signs": ""}
        return {"signs": text}
    if kind == "Sum" and param == "signs" and not isinstance(value, str):
        return {"signs": f"{_number(value):g}"}
    if kind in ("Demux", "Mux") and param in ("n_outputs", "n_inputs"):
        widths = _port_widths(value)
        if widths is not None:
            if kind == "Mux":       # its inputs take whatever width arrives
                return {param: len(widths)}
            return {param: len(widths),
                    "widths": f"[{' '.join(map(str, widths))}]"}
        if kind == "Demux":
            return {param: _param_value(block, param, value), "widths": ""}
    value = _filter_value(name, param, value)
    if kind == "Chirp" and key in ("f1", "f2"):     # Simulink's are in Hz
        value = _number(value) * 2 * np.pi
    return {param: _param_value(block, param, value)}


def _port_widths(value) -> list[int] | None:
    """``[2 1]`` given as the number of ports: the width of each, or None."""
    if isinstance(value, str):
        parts = value.strip().strip("[]").replace(",", " ").split()
        if not value.strip().startswith("["):
            return None
    else:
        parts = np.ravel(value)
    if len(parts) < 2:
        return None
    try:
        numbers = [float(v) for v in parts]
    except ValueError:
        numbers = []
    if not numbers or any(n < 1 or n != int(n) for n in numbers):
        raise MatlabError("The port widths must be positive whole numbers.")
    return [int(n) for n in numbers]


def _is_filter_coefficient(name, param: str) -> bool:
    """``'N'`` of a PID block: Simulink's derivative filter coefficient,
    the filter pole at N rad/s, which Evans stores as ``Tf = 1/N``."""
    return param == "Tf" and _norm(_as_text(name)) == "n"


def _is_pulse_width(name, param: str) -> bool:
    """``'PulseWidth'``: Simulink's percent of the period; Evans stores
    the fraction as ``duty``."""
    return param == "duty" and _norm(_as_text(name)) == "pulsewidth"


def _filter_value(name, param: str, value):
    """The value to store: N from MATLAB becomes ``Tf = 1/N``; a pulse
    width in percent becomes the duty fraction."""
    if _is_pulse_width(name, param):
        return _number(value) / 100.0
    if not _is_filter_coefficient(name, param):
        return value
    n = _number(value)
    if not n > 0:
        raise MatlabError("The filter coefficient N must be positive.")
    return 1.0 / n


def _param_value(block, param: str, value):
    """A value from MATLAB as the block stores it."""
    spec = block.spec(param)
    if isinstance(value, str):
        text = value.strip()
        if spec.kind == "bool":
            return text.lower() in ("on", "true", "1", "yes")
        if spec.kind == "int":
            return int(float(text))
        if spec.kind == "choice":
            return _choice(block, spec, text)
        return text
    if spec.kind == "bool":
        return bool(np.asarray(value).reshape(-1)[0])
    if spec.kind == "int":
        return int(_number(value))
    if spec.kind == "choice":
        # Product's 'Inputs', 2 comes as a number.
        text = _as_text(value) if np.asarray(value).dtype.kind in "OUS" \
            else f"{_number(value):g}"
        return _choice(block, spec, text)
    if spec.kind == "str":
        return _as_text(value)
    if np.iscomplexobj(value) and spec.complex:
        # Kept as text: a model file holds no complex numbers.
        parts = " ".join(f"{v.real:.17g}{v.imag:+.17g}i"
                         for v in np.ravel(value))
        return f"[{parts}]"
    if np.iscomplexobj(value) and np.any(np.imag(value)):
        raise MatlabError(f"'{param}' must be real: Evans blocks take real "
                          f"parameters.")
    arr = np.asarray(np.real(value), dtype=float)
    if spec.kind == "float":
        return float(arr.reshape(-1)[0]) if arr.size == 1 else arr.reshape(-1)
    if spec.kind == "vector":
        return arr.reshape(-1)
    return value


def _param_text(value) -> str:
    """A parameter as ``get_param`` returns it: text."""
    if isinstance(value, str):
        return value
    if isinstance(value, bool):
        return "on" if value else "off"
    if isinstance(value, (int, float, np.integer, np.floating)):
        return f"{float(value):.15g}"
    arr = np.asarray(value)
    if arr.dtype == object:
        return str(value)
    arr = np.atleast_1d(arr.astype(float))
    if arr.ndim == 1:
        return "[" + " ".join(f"{v:.15g}" for v in arr) + "]"
    return "[" + "; ".join(" ".join(f"{v:.15g}" for v in row)
                           for row in arr) + "]"


def _walk(model, prefix: str):
    """Every block's path and block, inside subsystems too."""
    for block in model:
        path = f"{prefix}/{block.block_id}"
        yield path, block
        if block.type_name == "Subsystem":
            yield from _walk(block.inner_model(), path)


def _block_at(model, parts: list[str]):
    """The block at ``parts`` (read-only: a subsystem's copy)."""
    from ..sim.model import ModelError
    target = model
    for depth, name in enumerate(parts):
        try:
            block = target.block(name)
        except ModelError:
            raise MatlabError(
                f"There is no block '{'/'.join([model.name, *parts[:depth + 1]])}'"
                f".") from None
        if depth == len(parts) - 1:
            return block
        if block.type_name != "Subsystem":
            raise MatlabError(f"'{name}' is not a subsystem.")
        target = block.inner_model()
    raise MatlabError("No block named.")


def _placement(model, parts: list[str]):
    target = model
    for name in parts[:-1]:
        target = _block_at(target, [name]).inner_model()
    return target.placement(parts[-1])


def _in_system(model, parts: list[str], fn) -> None:
    """Run ``fn`` on the (sub)system at ``parts``, writing a subsystem back."""
    if not parts:
        fn(model)
        return
    sub = _block_at(model, parts[:1])
    if sub.type_name != "Subsystem":
        raise MatlabError(f"'{parts[0]}' is not a subsystem.")
    inner = sub.inner_model()
    _in_system(inner, parts[1:], fn)
    model.set_contents(sub.block_id, inner.to_dict())


def _in_parent(model, parts: list[str], fn) -> None:
    """Run ``fn`` on the system that holds the block ``parts[-1]``."""
    _in_system(model, parts[:-1], fn)


def _edit_block(model, parts: list[str], fn, position=None) -> None:
    def edit(system):
        block = _block_at(system, parts[-1:])
        is_port = block.type_name in ("Inport", "Outport")
        number = block.params["order"] if is_port else None
        fn(system, block)
        if is_port and block.params["order"] != number:
            system.shift_ports(block.block_id)
        if position is not None:
            system.move(block.block_id, *_centre(position))
    _in_parent(model, parts, edit)


def _rename_check(model, parts: list[str], new: str) -> None:
    """Refuse a new name before anything is changed."""
    from ..sim.model import ModelError
    system = model
    for name in parts[:-1]:
        system = _block_at(system, [name]).inner_model()
    _block_at(system, parts[-1:])
    trial = system.copy()
    try:
        trial.rename(parts[-1], new)
    except ModelError as exc:
        raise MatlabError(
            f"set_param: {'/'.join([model.name, *parts])}: {exc}.") from None


def _rename_block(model, parts: list[str], new: str) -> None:
    old = parts[-1]
    if new == old:
        return
    if len(parts) == 1:
        model.rename(old, new)
        return

    def inside(system):
        sub = _block_at(system, parts[-2:-1])
        inner = sub.inner_model()
        inner.rename(old, new)
        system.set_contents(sub.block_id, inner.to_dict(),
                            renamed={old: new})

    _in_system(model, parts[:-2], inside)


def _centre(position) -> tuple[float, float]:
    """A Simulink Position ``[left top right bottom]`` as a centre point."""
    p = np.asarray(position, dtype=float).reshape(-1)
    if p.size != 4:
        raise MatlabError("Position is [left top right bottom].")
    return float((p[0] + p[2]) / 2), float((p[1] + p[3]) / 2)


def _free_spot(model) -> tuple[float, float]:
    """Right of whatever is there, so a scripted model is readable."""
    if len(model) == 0:
        return 0.0, 0.0
    xs = [model.placement(b.block_id).x for b in model]
    ys = [model.placement(b.block_id).y for b in model]
    return max(xs) + 160.0, float(np.median(ys))


def _port_spec(model, spec: str, output: bool) -> str:
    """``'Gain1/1'`` (Simulink) or ``'Gain1/in'`` as ``'Gain1.in'``."""
    from ..sim.model import ModelError
    block_name, _, port = spec.replace(".", "/").partition("/")
    try:
        block = model.block(block_name)
    except ModelError:
        raise MatlabError(f"There is no block '{block_name}' in "
                          f"{model.name}.") from None
    ports = block.outputs if output else block.inputs
    if not port:
        port = "1"
    if port.isdigit():
        index = int(port) - 1
        if not 0 <= index < len(ports):
            kind = "output" if output else "input"
            raise MatlabError(
                f"{block_name} has {len(ports)} {kind} port"
                f"{'s' if len(ports) != 1 else ''}; there is no port {port}.")
        port = ports[index]
    elif port not in ports:
        # Simulink writes 'sub/Enable', 'sub/Trigger' and 'sub/Ifaction'.
        wanted = {"ifaction": "action"}.get(port.lower(), port.lower())
        alike = [p for p in ports if p.lower() == wanted]
        if len(alike) == 1:
            return f"{block_name}.{alike[0]}"
        raise MatlabError(f"{block_name} has no port '{port}'; its ports are "
                          f"{', '.join(ports) or '(none)'}.")
    return f"{block_name}.{port}"

"""
Write the example models in src/evans/examples/, and the site's lab model
in site/assets/lab/.

    python tools/build_examples.py

The models are built here in code, so a change to the file format or to a
block's parameters means running this again rather than editing JSON. Each
one is simulated before it is saved, and the script stops if a run fails.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from evans.examples import FOLDER  # noqa: E402
from evans.sim import SimModel, simulate  # noqa: E402

#: Blocks 220 px apart, centre to centre: each wire gets a clear run.
STEP = 220


def dc_motor() -> SimModel:
    """
    The DC motor of the control tutorials: J = 0.01, b = 0.1, K = 0.01,
    R = 1, L = 0.5, so speed over voltage is
    K / ((Js + b)(Ls + R) + K²) = 0.01 / (0.005 s² + 0.06 s + 0.1001).
    """
    m = SimModel("dc_motor")
    m.settings.update(StopTime=3.0)
    m.add("Step", "r", x=-2 * STEP, y=0, step_time=0.0, final=1.0)
    m.add("Sum", "e", x=-STEP, y=0, signs="+-")
    # The PID knows the supply's limit. Without it the integrator winds up
    # and the speed overshoots 19 %, settling only after 3.85 s.
    m.add("PID", "C", x=0, y=0, Kp=100.0, Ki=200.0, Kd=10.0, Tf=0.01,
          limit=True, upper=12.0, lower=-12.0)
    m.add("Saturation", "V", x=STEP, y=0, upper=12.0, lower=-12.0)
    m.add("TransferFcn", "G", x=2 * STEP, y=0, num="0.01",
          den="0.005, 0.06, 0.1001")
    m.add("Scope", "speed", x=3 * STEP, y=0, title="Speed",
          open_at_start=True)
    m.connect("r", "e.in1")
    m.connect("e", "C")
    m.connect("C", "V")
    m.connect("V", "G")
    m.connect("G", "e.in2")
    m.connect("G", "speed")
    m.signal_names = {"G.out": "speed (rad/s)", "V.out": "voltage (V)"}
    m.annotations.append({
        "text": "The supply limits the voltage to ±12 V, and so does the PID "
                "block's Limit output. Turn that off to see the integrator "
                "wind up.", "x": -2 * STEP, "y": -110})
    return m


def cruise_control() -> SimModel:
    """A 1000 kg car with 50 N·s/m of drag: v' = (u − 50 v) / 1000."""
    m = SimModel("cruise_control")
    m.settings.update(StopTime=40.0)
    m.add("Step", "r", x=-2 * STEP, y=0, step_time=1.0, final=10.0)
    m.add("Sum", "e", x=-STEP, y=0, signs="+-")
    m.add("PID", "C", x=0, y=0, Kp=800.0, Ki=40.0, Kd=0.0)
    m.add("Saturation", "F", x=STEP, y=0, upper=3000.0, lower=-3000.0)
    m.add("TransferFcn", "G", x=2 * STEP, y=0, num="1", den="1000, 50")
    m.add("ToWorkspace", "v", x=3 * STEP, y=0, name="speed",
          format="Array")
    m.connect("r", "e.in1")
    m.connect("e", "C")
    m.connect("C", "F")
    m.connect("F", "G")
    m.connect("G", "e.in2")
    m.connect("G", "v")
    m.add("Scope", "speed_scope", x=3 * STEP, y=-110, title="Speed",
          open_at_start=True)
    m.connect("G", "speed_scope")
    m.signal_names = {"G.out": "speed (m/s)", "F.out": "force (N)"}
    m.annotations.append({
        "text": "Engine force limited to ±3000 N. After a run, the speed is "
                "out.speed at the console.", "x": -2 * STEP, "y": -110})
    return m


def inverted_pendulum() -> SimModel:
    """
    A unit pendulum (m = l = 1) about its upright position:
    θ'' = g·sin θ − 0.1·θ' + τ, with τ = −(40 θ + 10 θ') from a PD.
    Starts 0.2 rad off vertical.
    """
    m = SimModel("inverted_pendulum")
    m.settings.update(StopTime=5.0)
    m.add("Mux", "mx", x=-STEP, y=0, n_inputs=3)
    m.add("Fcn", "f", x=0, y=0,
          expr="9.81*sin(u(1)) - 0.1*u(2) + u(3)")
    m.add("Integrator", "w", x=STEP, y=0, x0=0.0)
    m.add("Integrator", "th", x=2 * STEP, y=0, x0=0.2)
    m.add("Gain", "Kp", x=STEP, y=180, gain=-40.0)
    m.add("Gain", "Kd", x=2 * STEP, y=180, gain=-10.0)
    m.add("Sum", "tau", x=0, y=180, signs="++")
    m.add("XYGraph", "phase", x=3 * STEP, y=90, title="Phase portrait")
    m.add("Scope", "angle", x=3 * STEP, y=-90, title="Angle",
          open_at_start=True)
    for name in ("Kp", "Kd", "tau"):
        m.orient(name, flip=True)
    m.connect("th", "mx.in1")
    m.connect("w", "mx.in2")
    m.connect("tau", "mx.in3")
    m.connect("mx", "f")
    m.connect("f", "w")
    m.connect("w", "th")
    m.connect("th", "Kp")
    m.connect("w", "Kd")
    m.connect("Kp", "tau.in1")
    m.connect("Kd", "tau.in2")
    m.connect("th", "angle")
    m.connect("th", "phase.x")
    m.connect("w", "phase.y")
    m.signal_names = {"th.out": "θ (rad)", "w.out": "ω (rad/s)",
                      "tau.out": "τ"}
    m.annotations.append({
        "text": "θ'' = g·sin θ − 0.1 θ' + τ, upright at θ = 0. The scope's "
                "view menu shows the phase portrait.",
        "x": -STEP, "y": -110})
    return m


def pid_saturation() -> SimModel:
    """
    The plant 1/(s+1)² under a PI controller (Kp = 2, Ki = 4) whose output is
    clipped to ±1.5, twice over. On top the clip follows the controller and
    its integrator winds up. Below, the PI is built from blocks and its
    Integrator is limited, so that the integral stops at the same bounds
    and has nothing to unwind.
    """
    m = SimModel("pid_saturation")
    m.settings.update(StopTime=20.0)
    m.add("Step", "r", x=-2 * STEP, y=100, step_time=0.0, final=1.0)

    # Windup: PI, then the clip.
    m.add("Sum", "e_w", x=-STEP, y=0, signs="+-")
    m.add("PID", "C_w", x=0, y=0, Kp=2.0, Ki=4.0, Kd=0.0)
    m.add("Saturation", "u_w", x=STEP, y=0, upper=1.5, lower=-1.5)
    m.add("TransferFcn", "G_w", x=2 * STEP, y=0, num="1", den="1, 2, 1")
    m.connect("r", "e_w.in1")
    m.connect("e_w", "C_w")
    m.connect("C_w", "u_w")
    m.connect("u_w", "G_w")
    m.connect("G_w", "e_w.in2")

    # Anti-windup: Kp·e + Ki·∫e, the integral limited to the clip's range.
    y = 300
    m.add("Sum", "e_a", x=-STEP, y=y, signs="+-")
    # The integral path is above the straight one, so that no wire passes
    # behind a block and the feedback runs below everything.
    m.add("Gain", "Kp_a", x=0, y=y, gain=2.0)
    m.add("Gain", "Ki_a", x=0, y=y - 100, gain=4.0)
    m.add("Integrator", "I_a", x=STEP, y=y - 100, limit=True, upper=1.5,
          lower=-1.5)
    m.add("Sum", "pi_a", x=2 * STEP, y=y, signs="++")
    m.add("Saturation", "u_a", x=3 * STEP, y=y, upper=1.5, lower=-1.5)
    m.add("TransferFcn", "G_a", x=4 * STEP, y=y, num="1", den="1, 2, 1")
    m.connect("r", "e_a.in1")
    m.connect("e_a", "Kp_a")
    m.connect("e_a", "Ki_a")
    m.connect("Ki_a", "I_a")
    m.connect("I_a", "pi_a.in1")
    m.connect("Kp_a", "pi_a.in2")
    m.connect("pi_a", "u_a")
    m.connect("u_a", "G_a")
    m.connect("G_a", "e_a.in2")
    m.add("Scope", "both", x=5 * STEP, y=150, n_inputs=2,
          title="Windup and anti-windup", open_at_start=True)
    m.connect("G_w", "both.in1")
    m.connect("G_a", "both.in2")
    m.signal_names = {"G_w.out": "windup", "G_a.out": "anti-windup"}
    m.annotations.append({
        "text": "Top: the clip after the PI; its integrator winds up and the "
                "output overshoots. Bottom: the integral is limited to the "
                "clip's range, so it does not. The PID block's Limit output "
                "does the same.",
        "x": -2 * STEP, "y": -120})
    return m


def motor_lab() -> SimModel:
    """
    The motor of the site's lab sheet (site/pages/lab.html), as its two
    equations: L i' + R i = V - K w and J w' + b w = K i - load. The numbers
    put its poles at -20 and -90, so that the sheet can be done by hand.
    It opens as the proportional loop with no load; the sheet says what to
    change.
    """
    m = SimModel("motor_lab")
    m.settings.update(StopTime=1.0)
    step = 160                          # nine columns: closer than STEP
    m.add("Step", "setpoint", x=-4 * step, y=0, step_time=0.0, final=50.0)
    m.add("Sum", "error", x=-3 * step, y=0, signs="+-")
    m.add("PID", "controller", x=-2 * step, y=0, Kp=0.2, Ki=0.0, Kd=0.0,
          upper=12.0, lower=-12.0)
    m.add("Saturation", "supply", x=-step, y=0, upper=12.0, lower=-12.0)
    m.add("Sum", "winding", x=0, y=0, signs="+-")
    m.add("TransferFcn", "electrical", x=step, y=0, num="0.04",
          den="0.02, 2")
    m.add("Step", "load", x=step, y=-130, step_time=0.5, final=0.0)
    m.add("Sum", "shaft", x=2 * step, y=0, signs="-+")
    m.add("TransferFcn", "mechanical", x=3 * step, y=0, num="1",
          den="0.0001, 0.001")
    m.add("Gain", "back_emf", x=step, y=130, gain=0.04)
    m.orient("back_emf", flip=True)
    m.add("Scope", "speed", x=4 * step, y=-130, title="Speed (rad/s)",
          open_at_start=True)
    m.add("Scope", "voltage", x=0, y=-130, title="Voltage (V)")
    for source, target in (
            ("setpoint", "error.in1"), ("error", "controller"),
            ("controller", "supply"), ("supply", "winding.in1"),
            ("winding", "electrical"), ("electrical", "shaft.in2"),
            ("load", "shaft.in1"),
            ("shaft", "mechanical"), ("mechanical", "back_emf"),
            ("back_emf", "winding.in2"), ("mechanical", "error.in2"),
            ("mechanical", "speed"), ("supply", "voltage")):
        m.connect(source, target)
    m.signal_names = {"mechanical.out": "speed",
                      "supply.out": "volts"}
    return m


BUILDERS = {
    "dc_motor.evx": dc_motor,
    "cruise_control.evx": cruise_control,
    "inverted_pendulum.evx": inverted_pendulum,
    "pid_saturation.evx": pid_saturation,
}


LAB = ROOT / "site/assets/lab"


def main() -> None:
    for path, build in [*((FOLDER / file, build) for file, build in BUILDERS.items()),
                        (LAB / "motor_lab.evx", motor_lab)]:
        model = build()
        result = simulate(model, t_end=float(model.settings["StopTime"]))
        model.save(path)
        print(f"{path.name}: {len(model)} blocks, {len(result.t)} samples")


if __name__ == "__main__":
    main()

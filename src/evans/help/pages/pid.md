# pid

PID controller as a transfer function, with an optional first-order filter on the derivative term.

## Syntax

    C = pid(Kp)
    C = pid(Kp, Ki)
    C = pid(Kp, Ki, Kd)
    C = pid(Kp, Ki, Kd, Tf)
    C = pid(Kp, Ki, Kd, Tf, Ts)
    C = pid(___, 'Ts', Ts)

## Description

`C = pid(Kp, Ki, Kd, Tf)` returns the parallel-form controller `Kp + Ki/s + Kd*s/(Tf*s + 1)`. Arguments left out are zero, so `pid(Kp)` is a pure gain, `pid(Kp, Ki)` a PI controller and `pid(Kp, Ki, Kd)` an ideal PID `(Kd s^2 + Kp s + Ki)/s`. `Tf` is the time constant of the derivative filter; a small positive value keeps the controller proper and limits its high-frequency gain.

With a sample time `Ts` the controller is discrete, with forward Euler for both terms, MATLAB's default: `Kp + Ki*Ts/(z - 1) + Kd*(z - 1)/(Tf*(z - 1) + Ts)`. The `IFormula` and `DFormula` options are not supported.

The result is an ordinary transfer function, which also has the gains as `C.Kp`, `C.Ki`, `C.Kd` and `C.Tf`, as a MATLAB `pid` object does. Arithmetic with it (`C*G`, `-C`) gives a plain model without them. `C.Kp = 5` rebuilds the controller with that gain. An ideal PD or PID has no state-space form, so with a state-space model the result is a transfer function.

Close the loop with [feedback](feedback): `T = feedback(C*G, 1)`. To pick the gains, [zn](zn) gives Ziegler-Nichols values and [pidtune](pidtune) computes them for a crossover frequency; [pidtuner](pidtuner) opens an interactive tuner.

## Example

```matlab
G = tf(1, [1 3 2]);
C = pid(10, 8, 1, 0.01);
T = feedback(C*G, 1);
step(T)
info = stepinfo(T);
fprintf('Settling time: %.2f s\n', info.SettlingTime)
```

## See also

[feedback](feedback) · [zn](zn) · [pidtune](pidtune) · [lead](lead) · [lag](lag) · [stepinfo](stepinfo)

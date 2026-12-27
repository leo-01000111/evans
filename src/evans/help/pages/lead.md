# lead

Lead compensator `K*(tau*s + 1)/(alpha*tau*s + 1)` with `alpha < 1`, for adding phase near the crossover frequency.

## Syntax

    C = lead(K, alpha, tau)
    C = lead(K, alpha)
    C = lead(K)
    C = lead()

## Description

`C = lead(K, alpha, tau)` returns `K*(tau*s + 1)/(alpha*tau*s + 1)`. The zero is at `-1/tau` and the pole at `-1/(alpha*tau)`, further left because `alpha` lies between 0 and 1. The compensator adds phase between the two corner frequencies, most of it at `w = 1/(tau*sqrt(alpha))`, where it adds `asin((1 - alpha)/(1 + alpha))`. Its gain is `K` at low frequency and `K/alpha` at high frequency.

To raise the phase margin, put the maximum phase at the new crossover frequency `wc`:

1. Read the plant's phase at `wc`. The lead must add `phi`, the margin you want less `180 + phase`.
2. `alpha = (1 - sin(phi))/(1 + sin(phi))`.
3. `tau = 1/(wc*sqrt(alpha))` puts the maximum at `wc`.
4. `K = sqrt(alpha)/abs(G(j*wc))` makes the loop gain 1 there.

Check the result with [margin](margin). One lead adds 60 degrees at most in practice; ask for less, or use two.

Arguments left out take the defaults `K = 1`, `alpha = 0.1`, `tau = 1`. An `alpha` of 1 or more is an error; that shape is a [lag](lag) compensator.

`lead` is part of Evans and has no counterpart in MATLAB's Control System Toolbox, so scripts that use it will not run in MATLAB. There, write the same compensator with [tf](tf).

## Example

```matlab
% 50 degrees of phase margin at 5 rad/s
G = tf(10, [1 1 0]);
wc = 5;
at = evalfr(G, 1i*wc);
phi = 50 - (180 + rad2deg(angle(at)))
alpha = (1 - sind(phi))/(1 + sind(phi))
tau = 1/(wc*sqrt(alpha))
K = sqrt(alpha)/abs(at)
C = lead(K, alpha, tau);
margin(C*G)
```

## See also

[lag](lag) · [pid](pid) · [margin](margin) · [bode](bode) · [sisotool](sisotool)

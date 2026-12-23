# tf

Transfer function model from numerator and denominator polynomials, or the Laplace variable `s` for writing one as an expression.

## Syntax

    G = tf(num, den)
    G = tf(num, den, Ts)
    G = tf(num, den, 'Ts', Ts)
    s = tf('s')
    z = tf('z', Ts)
    G = tf(sys)

## Description

`G = tf(num, den)` builds the continuous-time transfer function `num(s)/den(s)`. `num` and `den` are row vectors of coefficients in descending powers of `s`, so `tf([1 3], [1 2 1])` is `(s + 3)/(s^2 + 2s + 1)`. The model is displayed as a ratio of polynomials.

`G = tf(num, den, Ts)` builds a discrete-time transfer function in `z` with sample time `Ts` seconds; the sample time can also be given as the property `'Ts'`. `Ts = -1` means an unspecified sample time; combined with a model that has one, the result takes it.

The properties can be read as in MATLAB: `G.Numerator{1}` and `G.Denominator{1}` (the numerator is padded with leading zeros to the length of the denominator), `G.Ts`, `G.TimeUnit`, `G.Variable`; for a state-space model `P.A`, `P.B`, `P.C`, `P.D`. They are read-only here: assigning one, or `set(G, ...)` and `get(G, ...)`, is not supported.

`s = tf('s')` returns the Laplace variable, so a transfer function can be written the way it is written on paper: `G = 4/(s^2 + 2*s + 4)`. In Evans `s` is already defined when a console or script starts, so the line is optional; see [s](s). `z = tf('z', Ts)` does the same for a discrete-time model with sample time `Ts`; `z = tf('z')` leaves the sample time unspecified (`-1`). `zpk('s')` and `zpk('z', Ts)` work the same way.

`G = tf(num, den)` with cell arrays builds a model with several inputs and outputs: `tf({1 2; 3 4}, {[1 1] [1 2]; [1 3] [1 4]})` is 2-by-2, entry `(i, j)` being output `i` from input `j`. A plain vector on one side is used for every entry, and the two cells must have the same size. The coefficients must be real: a complex coefficient is an error, since Evans models are real.

`G = tf(sys)` converts a state-space model to a transfer function, as [ss2tf](ss2tf) does; a model with several inputs and outputs is converted entry by entry. Round-off from the conversion can leave a tiny coefficient such as `8.9e-16 s` in the numerator.

`tf(K)` is the static gain `K`, as in MATLAB; a matrix `K` gives one gain per input and output. Evans has no empty model, so `tf()` with no inputs is an error. Evans has no exact time delays, so `tf(num, den, 'InputDelay', T)` (or `'OutputDelay'`, `'IODelay'`) stops with an error rather than drop the delay; multiply by a Padé approximation instead, `G*pade(T, 3)`, see [pade](pade). Naming properties such as `'Name'` are accepted and change nothing; an unknown property is an error.

To read the coefficients back as vectors, use [tfdata](tfdata).

## Example

```matlab
G = tf([1 3], [1 2 1])
H = 4/(s^2 + 2*s + 4)
step(G, H)
```

`'InputName'`, `'OutputName'` and (for `ss`) `'StateName'` given to the constructor are kept, and `set(G, 'InputName', 'u')` as a statement changes `G`. `'Variable', 'p'` prints the model in `p`; `'q'` and `'z^-1'` are not supported. A model with no dynamics prints its gain and `Static gain.`. Combining a tf with an ss gives an ss, in either order.

## See also

[s](s) · [zpk](zpk) · [ss](ss) · [tfdata](tfdata) · [feedback](feedback) · [minreal](minreal)

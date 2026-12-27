# Enter a plant and see its response

Three ways to give Evans the system you want to study.

## From the Start page

Type the coefficients of the numerator and the denominator, highest power first, and press **Analyse**. For `4/(s² + 1.2s + 4)` the numerator is `4` and the denominator `1 1.2 4`. The buttons underneath load a ready-made system. Analyse opens with the step response, the Bode plot, the root locus and the metrics of the loop with your system as its plant `G(s)`.

## In the loop

On Analyse, press **Edit loop**. The side panel shows the loop as a diagram: the plant `G`, the controllers `K₁` and `K₂`, and the sensor `H`. Click a block and choose how to describe it under **Mode**: coefficients, an expression such as `(s+2)/(s^2+2*s+1)`, zeros and poles, a first- or second-order system given by its time constant or its damping, or a delay. **Apply** redraws every pane; Ctrl+Z takes it back.

## At the prompt

Press Ctrl+3 for the console and write the system the way it is on paper.

```matlab
G = 4/(s^2 + 1.2*s + 4)
step(G)
```

`arch.set_block('G', G)` puts it in the loop on Analyse. The **Plant** menu there lists the systems you have made in the console too.

## See also

[tf](tf) · [zpk](zpk) · [ss](ss) · [s](s) · [step](step) · [pade](pade)

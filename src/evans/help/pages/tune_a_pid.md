# Tune a PID controller

From a plant to working gains, with sliders or at the prompt.

## With the sliders

[Enter the plant](enter_a_plant) first. Then, on Analyse, open the side panel (Ctrl+\) and go to **Design**, **PID**. Choose the type under **Controller** and move two sliders:

- **Response time**: to the left is slower and calmer, to the right faster.
- **Transient behaviour**: from aggressive to robust.

The first gains shown are a proposal: **Use these gains** puts them in the loop as they are. The controller goes into `K₂` as you move, so the panes beside the panel show the result at once. A whole drag is one step of Undo, and Reset goes back to the controller you had before.

For a PID block in a diagram on Model, right-click it and choose **Tune…**.

## At the prompt

[pidtune](pidtune) finds the gains for a plant. A crossover frequency as the third argument asks for a faster or slower loop.

```matlab
G = 1/((s + 1)*(s + 2)*(s + 5));
C = pidtune(G, 'PI')
T = feedback(C*G, 1);
stepinfo(T)
```

`arch.set_block('K2', C)` puts the result in the loop on Analyse.

## Which type

A PI removes the steady-state error to a step. The derivative part of a PID adds damping but amplifies measurement noise, so give it a filter (**Tf** in the panel). With a plant that has an integrator of its own, a PD or a P can be enough.

## See also

[pidtune](pidtune) · [pid](pid) · [pidtuner](pidtuner) · [stepinfo](stepinfo) · [read_the_margins](read_the_margins)

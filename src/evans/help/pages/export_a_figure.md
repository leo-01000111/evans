# Get a figure into a report

Save a plot as a picture or as numbers, from the window or from a script.

## From the window

Press Ctrl+Shift+E to export what is in front of you: the panes on Analyse, the diagram on Model or the current figure on Console. For one Analyse plot on a white page, click the pane and choose File ▸ Export ▸ Active pane as figure. A console figure also has **Save…** above it, and the same on a right-click: PNG for a slide, SVG for a document that will be printed, or CSV for the numbers.

## From a script

[exportgraphics](exportgraphics) and [print](print) take the kind of file from the name. PDF, EPS and SVG stay sharp at any size, so they suit a report; for a PNG, 300 dots per inch is enough for print.

```matlab
G = 4/(s^2 + 1.2*s + 4);
step(G)
title('Step response of the plant')
exportgraphics(gcf, 'step.pdf')
exportgraphics(gcf, 'step.png', 'Resolution', 300)
```

The files land in the current folder; [pwd](pwd) says which one that is.

## A whole report

In the Live tab of the console, text, code, results and figures sit in one document. Its Export button writes it as LaTeX with the figures beside it, and as a PDF when a TeX program is installed.

## See also

[exportgraphics](exportgraphics) · [print](print) · [saveas](saveas) · [title](title) · [legend](legend)

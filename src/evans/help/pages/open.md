# open

Show a file in the app, or load a MAT-file.

## Syntax

    open(name)
    S = open('data.mat')

## Description

`open` shows a script, a live script or an Evans model where it belongs in the app. With a MAT-file it returns the variables in a struct, as [load](load) does.

Simulink models and documents are not opened.

## Example

```matlab
x = 1:3;
save('data.mat', 'x')
S = open('data.mat');
S.x
```

## See also

[edit](edit) · [load](load)

# play

Start an audioplayer.

## Syntax

    play(p)

## Description

`play(p)` starts the sound of an [audioplayer](audioplayer) and returns at once. It always starts from the beginning. With no audio output a warning is printed once.

## Example

```matlab
p = audioplayer(zeros(800, 1), 8000);
play(p)
```

## See also

[audioplayer](audioplayer) · [stop](stop) · [playblocking](playblocking)

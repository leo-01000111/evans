# playblocking

Play an audioplayer and wait for its end.

## Syntax

    playblocking(p)

## Description

`playblocking(p)` plays the sound of an [audioplayer](audioplayer) and returns when it is over.

## Example

```matlab
p = audioplayer(zeros(800, 1), 8000);
playblocking(p)
```

## See also

[play](play) · [stop](stop)

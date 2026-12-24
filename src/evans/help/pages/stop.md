# stop

Stop an audioplayer.

## Syntax

    stop(p)

## Description

`stop(p)` ends the sound that [play](play) started.

## Example

```matlab
p = audioplayer(zeros(800, 1), 8000);
play(p)
stop(p)
```

## See also

[play](play) · [audioplayer](audioplayer)

# isplaying

Whether an audioplayer is playing.

## Syntax

    tf = isplaying(p)

## Description

`isplaying(p)` is true from [play](play) until the sound ends or [stop](stop) is called.

## Example

```matlab
p = audioplayer(zeros(800, 1), 8000);
isplaying(p)
```

## See also

[play](play) · [stop](stop)

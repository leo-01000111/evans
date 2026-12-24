# audioplayer

An object that plays sound.

## Syntax

    p = audioplayer(y, fs)

## Description

`audioplayer` holds the samples `y` and the sample rate `fs` in Hz. Start it with [play](play) and end it with [stop](stop). `p.SampleRate`, `p.TotalSamples`, `p.NumChannels` and `p.Running` can be read.

## Example

```matlab
fs = 8000;
p = audioplayer(sin(2*pi*440*(0:1/fs:0.2)), fs);
play(p)
stop(p)
```

## See also

[play](play) · [sound](sound) · [audioread](audioread)

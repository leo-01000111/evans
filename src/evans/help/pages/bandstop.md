# bandstop

Remove one band of frequencies.

## Syntax

    y = bandstop(x, wpass)
    y = bandstop(x, fpass, fs)
    y = bandstop(..., 'Steepness', s, 'StopbandAttenuation', a)

## Description

`bandstop` removes the frequencies between `fpass(1)` and `fpass(2)`, with `fs` the sample rate. Without `fs` the frequency is relative to the Nyquist frequency, between 0 and 1. A matrix is filtered column by column.

The filter is a linear-phase FIR filter with its delay removed, or an elliptic filter run forwards and backwards when the signal is too short for one. `'Steepness'` (0.5 to 1, default 0.85) sets how narrow the transition is and `'StopbandAttenuation'` (default 60 dB) how much is removed. The design differs from MATLAB's in its details, so the last digits do too.

## Example

```matlab
fs = 1000;
t = 0:1/fs:1;
x = sin(2*pi*10*t) + sin(2*pi*200*t);
y = bandstop(x, [100 300], fs);
plot(t, x, t, y)
```

## See also

[lowpass](lowpass) · [highpass](highpass) · [bandpass](bandpass) · [filtfilt](filtfilt)

# highpass

Remove what is below a frequency.

## Syntax

    y = highpass(x, wpass)
    y = highpass(x, fpass, fs)
    y = highpass(..., 'Steepness', s, 'StopbandAttenuation', a)

## Description

`highpass` keeps the frequencies above `fpass`, with `fs` the sample rate. Without `fs` the frequency is relative to the Nyquist frequency, between 0 and 1. A matrix is filtered column by column.

The filter is a linear-phase FIR filter with its delay removed, or an elliptic filter run forwards and backwards when the signal is too short for one. `'Steepness'` (0.5 to 1, default 0.85) sets how narrow the transition is and `'StopbandAttenuation'` (default 60 dB) how much is removed. The design differs from MATLAB's in its details, so the last digits do too.

## Example

```matlab
fs = 1000;
t = 0:1/fs:1;
x = sin(2*pi*10*t) + sin(2*pi*200*t);
y = highpass(x, 100, fs);
plot(t, x, t, y)
```

## See also

[lowpass](lowpass) · [bandpass](bandpass) · [bandstop](bandstop) · [filtfilt](filtfilt)

"""
Write the three live scripts in ``tests/fixtures/labs`` and the functions they call.

They exercise what a student's lab does: a spectrum with aliasing, an audio file
squeezed through a band-limited codec, and a sampled oscillator. Run it again to
rebuild them: ``python tools/build_lab_fixtures.py``.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from evans.console.live import Cell, CellKind, LiveDocument, write_mlx  # noqa: E402

OUT = ROOT / "tests" / "fixtures" / "labs"

title = lambda s: Cell.text(s, CellKind.TITLE)                          # noqa: E731
part = lambda s: Cell.text(s, CellKind.HEADING, section_break=True)     # noqa: E731
text, code = Cell.text, Cell.code

SPECTRUM = [
    title("Spectrum of a sampled tone"),
    part("The signal"),
    text("A tone that fits the window exactly: five periods in 128 samples."),
    code("N = 128;\nrate = 1000;\ntone = 5*rate/N;\nk = 0:N-1;"),
    text("It is zero outside the window."),
    code("x = @(k) (k>=0 & k<N).*(0.5*sin(2*pi*tone*k/rate));\n\nstem(k, x(k))"),
    part("Its transform"),
    code("[f, X] = scaled_dft(x(k), N, rate);\nplot(f, abs(X))"),
    text("Its peaks:"),
    code("[height, where] = findpeaks(abs(X), f, 'MinPeakHeight', 0.1*max(abs(X)))"),
    text("The second peak is the alias of the first.\n\n"
         "alias = min over m of |+/- tone + m\\*r_s|"),
    code("alias = rate - tone"),
    part("Zero padding"),
    code("plot(f, abs(X), 'x')"),
    text("The same transform at 4096 frequencies:"),
    code("[f_fine, X_fine] = scaled_dft(x(k), 4096, rate);\nplot(f_fine, abs(X_fine))"),
    part("A tone between two bins"),
    code("tone = 5.7*rate/N\nx = @(k) (k>=0 & k<N).*(0.5*sin(2*pi*tone*k/rate));"),
    text("Its energy leaks into the bins around it."),
    code("[f_off, X_off] = scaled_dft(x(k), N, rate);\n"
         "[height_off, where_off] = findpeaks(abs(X_off), f_off, "
         "'MinPeakHeight', 0.1*max(abs(X_off)))"),
    text("Plotting a complex spectrum keeps its real part, with a warning."),
    code("plot(f_off, X_off)"),
]

CODEC = [
    title("A band-limited codec"),
    part("Listen"),
    # A folder called tune.wav, and a Windows path: both happen in real labs.
    code('[y, rate] = audioread("tune.wav\\tune.wav");\n'
         'info = audioinfo("tune.wav\\tune.wav")\n'
         "sound(y, rate, info.BitsPerSample);\npause(length(y)/rate + 0.5);"),
    part("Encode and decode"),
    text("Only the band below 8 kHz is kept."),
    code("low = 0;\nhigh = 8000;\n"
         "[count, peak] = encode_band(y, rate, info.BitsPerSample, low, high, "
         '"small\\tune.wav");'),
    text("Decoding puts the other half of the spectrum back."),
    code('[z, rate_out, bits_out] = decode_band("small\\tune.wav", low, high, count, peak);'),
    text("And listen again:"),
    code("sound(z, rate_out, bits_out)"),
]

OSCILLATOR = [
    title("Sampling an oscillator"),
    Cell.code("wn = 2;\nT = 0.1;\nGc = tf(wn^2, [1 0 wn^2]);\nGd = c2d(Gc, T, 'zoh')\n"
              "[b, a] = tfdata(Gd, 'v')\n\n"
              "% the same in state space\n"
              "Pc = ss([0 1; -wn^2 0], [0; wn^2], [1 0], 0);\n"
              "[Phi, Gam, Cd, Dd] = ssdata(c2d(Pc, T, 'zoh'));\n\n"
              "Phi, Gam, Cd, Dd", section_break=True),
]

FUNCTIONS = {
    "scaled_dft.m": """\
function [f, X] = scaled_dft(x, points, rate)
% The transform of a sampled signal, scaled by the sample time.
% f is a row of frequencies in Hz, X a column.
f = (0:points-1)*rate/points;
X = fft(x(:), points)/rate;
end
""",
    "encode_band.m": """\
function [count, peak] = encode_band(y, rate, bits, low, high, name)
% Store the spectrum between low and high as a two-channel sound file:
% the real part on the left, the imaginary part on the right.
Y = fft(y(:));
count = numel(Y);
band = 1 + (round(count*low/rate):round(count*high/rate));
pair = [real(Y(band)) imag(Y(band))];
peak = 1.01*max(abs(pair(:)));
audiowrite(name, pair/peak, rate, 'BitsPerSample', bits);
end
""",
    "decode_band.m": """\
function [y, rate, bits] = decode_band(name, low, high, count, peak)
% Rebuild the signal encode_band stored. The other half of the spectrum
% is the mirror image, since the signal is real.
[pair, rate] = audioread(name);
info = audioinfo(name);
bits = info.BitsPerSample;
band = 1 + (round(count*low/rate):round(count*high/rate));
Y = zeros(count, 1);
Y(band) = peak*(pair(:,1) + 1j*pair(:,2));
mirrored = band(band > 1);
Y(count + 2 - mirrored) = conj(Y(mirrored));
y = real(ifft(Y));
end
""",
}


def main() -> None:
    for name, cells in (("spectrum", SPECTRUM), ("codec", CODEC), ("oscillator", OSCILLATOR)):
        write_mlx(LiveDocument(cells), OUT / f"{name}.mlx")
    for name, source in FUNCTIONS.items():
        (OUT / name).write_text(source, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()

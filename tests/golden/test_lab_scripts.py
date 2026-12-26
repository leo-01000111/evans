"""
Three lab-style live scripts, run as they are.

``tests/fixtures/labs`` holds them with the function files they call:
``spectrum`` (the DFT of a sampled tone, aliasing, zero padding), ``codec``
(an audio file through a band-limited FFT codec, with playback) and
``oscillator`` (``c2d`` of a resonator). Each one's code cells are run in order
from a copy of that folder, as MATLAB would run them with it as the current
folder. ``tools/build_lab_fixtures.py`` writes them.
"""

from __future__ import annotations

import shutil
import zipfile
from pathlib import Path
from xml.etree import ElementTree

import numpy as np
import pytest

from evans.console import Interpreter, matlab_runtime, set_figure_sink
from evans.console.figures import recording_sink

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "labs"
_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def mlx_code_cells(path: Path) -> list[str]:
    """
    The code of a live script, one string per code paragraph.

    An ``.mlx`` is a zip; ``matlab/document.xml`` holds paragraphs, and the
    code ones carry ``<w:pStyle w:val="code"/>``.
    """
    with zipfile.ZipFile(path) as archive:
        root = ElementTree.fromstring(archive.read("matlab/document.xml"))
    cells = []
    for para in root.iter(f"{_W}p"):
        style = para.find(f"{_W}pPr/{_W}pStyle")
        if style is not None and style.get(f"{_W}val") == "code":
            cells.append("".join(t.text or "" for t in para.iter(f"{_W}t")))
    return cells


@pytest.fixture
def sink():
    recorder = recording_sink()
    previous = set_figure_sink(recorder)
    yield recorder
    set_figure_sink(previous)


@pytest.fixture
def folder(tmp_path):
    """A scratch copy of the fixtures: the codec writes small\\tune.wav."""
    target = tmp_path / "labs"
    shutil.copytree(FIXTURES, target)
    return target


@pytest.fixture
def silent(monkeypatch):
    """No speakers and no waiting: record what would have been played."""
    played: list[tuple[np.ndarray, float]] = []
    waited: list[float] = []

    def play(data, rate):
        played.append((data, rate))
        return True

    monkeypatch.setattr(matlab_runtime, "_play", play)
    monkeypatch.setattr(matlab_runtime, "_pause_for", waited.append)
    return played, waited


def run_live_script(it: Interpreter, name: str, folder: Path):
    """Run every code cell of ``name.mlx`` in order; insist each succeeds."""
    transcript = []
    for cell in mlx_code_cells(folder / f"{name}.mlx"):
        results = it.run_script(cell, "matlab", folder=str(folder))
        failed = [r for r in results if r.error]
        assert not failed, f"{name}: {failed[0].source!r} → {failed[0].error}"
        transcript += [r.display() for r in results]
    return "\n".join(transcript)


def test_code_cells_are_extracted_in_order():
    cells = mlx_code_cells(FIXTURES / "spectrum.mlx")
    assert cells[0].startswith("N = 128;\nrate = 1000;")
    assert any("scaled_dft" in c for c in cells)
    assert any("sound(y, rate, info.BitsPerSample);" in c
               for c in mlx_code_cells(FIXTURES / "codec.mlx"))


def test_the_spectrum_of_a_tone(sink, folder):
    it = Interpreter()
    out = run_live_script(it, "spectrum", folder)
    ns = it.namespace
    rate, tone = 1000, 5 * 1000 / 128
    # The tone sits exactly on bin 5: two peaks, at tone and rate - tone,
    # each N/2 * amplitude / rate high.
    np.testing.assert_allclose(ns["where"], [[tone], [rate - tone]])
    np.testing.assert_allclose(ns["height"], [[0.032], [0.032]], rtol=1e-9)
    assert np.shape(ns["height"]) == (2, 1)         # a column, like abs(X)
    # scaled_dft.m: f is a row, the transform a column.
    assert np.shape(ns["f_fine"]) == (4096,) and np.shape(ns["X_fine"]) == (4096, 1)
    # Between two bins the energy leaks; the peaks are the bins nearest the
    # tone and its alias, as scipy finds them too.
    from scipy.signal import find_peaks
    k = np.arange(128)
    spectrum = np.abs(np.fft.fft(0.5 * np.sin(2 * np.pi * 5.7 / 128 * k))) / rate
    expected = find_peaks(spectrum, height=0.1 * spectrum.max())[0]
    np.testing.assert_allclose(ns["where_off"].ravel(), expected / 128 * rate)
    np.testing.assert_allclose(ns["where_off"].ravel(), [46.875, 953.125])
    assert "Imaginary parts of complex X and/or Y arguments ignored" in out
    assert len(sink.figures) == 5                  # one per plot call


def test_the_codec_round_trip(sink, folder, silent):
    played, waited = silent
    it = Interpreter()
    out = run_live_script(it, "codec", folder)
    ns = it.namespace
    assert ns["rate"] == 44100 and np.shape(ns["y"]) == (300000, 1)
    assert ns["info"].BitsPerSample == 16 and ns["info"].NumChannels == 1
    assert "TotalSamples: 300000" in out
    # encode_band.m wrote a two-channel file next to the script, in small\\.
    assert (folder / "small" / "tune.wav").is_file()
    assert not (FIXTURES / "small").exists()
    # decode_band.m rebuilt the signal from the band below 8 kHz.
    y, z = ns["y"].reshape(-1), ns["z"].reshape(-1)
    assert z.shape == y.shape and np.isrealobj(z)
    spectrum = np.fft.fft(y)
    k = np.arange(y.size)
    band = (np.minimum(k, y.size - k) <= round(y.size * 8000 / 44100))
    expected = np.real(np.fft.ifft(np.where(band, spectrum, 0)))
    assert np.max(np.abs(z - expected)) < 2e-3
    assert ns["bits_out"] == 16 and ns["rate_out"] == 44100
    # Both sound() calls played; pause() waited the clip's length.
    assert len(played) == 2 and played[0][1] == 44100
    assert waited == [pytest.approx(300000 / 44100 + 0.5)]


def test_the_sampled_oscillator(sink, folder):
    it = Interpreter()
    out = run_live_script(it, "oscillator", folder)
    # zoh of w²/(s²+w²): (1-cos wT)(z+1)/(z²-2cos(wT)z+1)
    c = np.cos(2 * 0.1)
    np.testing.assert_allclose(it.namespace["b"], [0, 1 - c, 1 - c], atol=1e-12)
    np.testing.assert_allclose(it.namespace["a"], [1, -2 * c, 1], atol=1e-12)
    assert "Sample time: 0.1000 seconds" in out

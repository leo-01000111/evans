"""A save or an open that fails part way leaves what was there."""

import json

import numpy as np
import pytest

from evans.console import Interpreter
from evans.sim.model import ModelError, SimModel


@pytest.mark.parametrize("version", ["", ", '-v7.3'"])
@pytest.mark.parametrize("append", ["", ", '-append'"])
def test_a_mat_save_that_fails_keeps_the_old_file(tmp_path, monkeypatch,
                                                  version, append):
    if version:
        pytest.importorskip("h5py")
    path = tmp_path / "keep.mat"
    it = Interpreter()
    it.run_script(f"A = magic(4); B = 2; save('{path.as_posix()}', 'A', 'B'"
                  f"{version})", "matlab")
    before = path.read_bytes()

    def full_disk(*_args, **_kwargs):
        raise OSError(28, "No space left on device")

    if version:
        from evans.console import matfile73
        monkeypatch.setattr(matfile73._Writer, "put", full_disk)
    else:
        import scipy.io.matlab._mio5 as mio5
        monkeypatch.setattr(mio5.VarWriter5, "write_top", full_disk)
    result = it.run_script(f"C = 3; save('{path.as_posix()}', 'C'{version}"
                            f"{append})", "matlab")
    assert any(r.error for r in result)
    assert path.read_bytes() == before
    assert [p.name for p in tmp_path.iterdir()] == ["keep.mat"]


def test_a_mat_file_without_the_ending_is_still_written(tmp_path):
    it = Interpreter()
    it.run_script(f"A = 5; save('{(tmp_path / 'x').as_posix()}', 'A');"
                   f"clear A; load('{(tmp_path / 'x').as_posix()}')", "matlab")
    assert np.asarray(it.namespace["A"]).item() == 5


@pytest.mark.parametrize("value", ["12", None, True, float("nan")])
def test_a_block_with_no_position_is_refused(value):
    model = SimModel("m")
    model.add("Gain", "g")
    data = model.to_dict()
    data["blocks"][0]["x"] = value
    with pytest.raises(ModelError, match="not a position"):
        SimModel.from_dict(data)


def test_a_model_that_cannot_be_drawn_leaves_the_open_one(monkeypatch):
    pytest.importorskip("PySide6", reason="Qt not available")
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    assert app
    from evans.ui.sim import canvas as canvas_module
    from evans.ui.sim.canvas import SimCanvas
    mine = SimModel("mine")
    mine.add("Gain", "g")
    canvas = SimCanvas(mine)
    other = SimModel("other")
    other.add("Constant", "c")
    other.add("Scope", "s")
    draw = canvas_module.add_diagram

    def fails(scene, model):
        if model is other:
            draw(scene, model)
            raise TypeError("a list where a tag belongs")
        return draw(scene, model)

    monkeypatch.setattr(canvas_module, "add_diagram", fails)
    with pytest.raises(TypeError):
        canvas.set_model(other)
    assert canvas.model is mine and list(canvas._blocks) == ["g"]
    assert not canvas._scene.signalsBlocked()
    assert json.dumps(canvas.model.to_dict())

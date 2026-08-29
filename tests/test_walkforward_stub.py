import pytest

from pathlib import Path
import importlib.util


def test_walkforward_stub_raises():
    path = Path(__file__).resolve().parents[1] / "research" / "run_wf.py"
    spec = importlib.util.spec_from_file_location("run_wf", path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    with pytest.raises(NotImplementedError, match="v0.1: walk-forward not implemented"):
        mod.main()

"""Keep tests away from the real halt files."""

import pytest

from execution import halt


@pytest.fixture(autouse=True)
def isolated_halt_files(tmp_path_factory, monkeypatch):
    folder = tmp_path_factory.mktemp("halt")
    monkeypatch.setattr(halt, "MANUAL_HALT_PATH", folder / "halt.json")
    monkeypatch.setattr(halt, "AUTO_HALT_PATH", folder / "auto_halt.json")

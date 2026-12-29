"""Signal and config files must survive a bad write and be found from any folder."""

import json
from unittest.mock import MagicMock

import pytest

from macro import sector_scores
from strategy_b import dharma
from strategy_e import cointegration, engine, paper_tracker, signals


def test_a_bad_signal_does_not_truncate_the_last_good_file(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    out = tmp_path / "data/signals/strategy_e_latest.json"
    out.parent.mkdir(parents=True)
    out.write_text('[{"pair_id": "OLD"}]', encoding="utf-8")
    monkeypatch.setattr(cointegration, "load_pairs_from_config", lambda: [MagicMock()])
    monkeypatch.setattr(signals, "compute_signals", lambda pairs: [MagicMock()])
    monkeypatch.setattr(paper_tracker, "process_signals", lambda *a, **k: (0, 0))
    monkeypatch.setattr(paper_tracker, "get_open_positions", lambda: [])

    engine.run_strategy_e()

    assert json.loads(out.read_text(encoding="utf-8")) == [{"pair_id": "OLD"}]


def test_legend_holdings_load_from_any_folder(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(dharma, "_legend_cache", None)
    assert any(dharma._load_legend().values())


def test_macro_policy_is_found_from_any_folder(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    assert sector_scores._POLICY_PATH.exists()


@pytest.mark.parametrize(
    "path",
    ["data/signals/strategy_e_latest.json", "../data/signals/strategy_e_latest.json"],
)
def test_committed_signal_file_is_valid_json(path):
    from pathlib import Path

    full = Path(__file__).parents[1] / path
    if full.exists():
        json.loads(full.read_text(encoding="utf-8"))


@pytest.mark.parametrize("folder", ["data/raw", "data/signals", "../data/signals"])
def test_committed_sample_files_are_marked_as_samples(folder):
    from pathlib import Path

    note = Path(__file__).parents[1] / folder / "README.md"
    assert "sample" in note.read_text(encoding="utf-8").lower()

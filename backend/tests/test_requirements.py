"""Packages the server needs at startup must be declared, not just installed."""

from pathlib import Path


def test_form_upload_dependency_is_declared():
    text = (Path(__file__).parents[1] / "requirements.txt").read_text(encoding="utf-8")
    assert any(line.startswith("python-multipart") for line in text.splitlines())


def test_yfinance_pin_can_still_reach_yahoo():
    text = (Path(__file__).parents[1] / "requirements.txt").read_text(encoding="utf-8")
    pin = next(line for line in text.splitlines() if line.startswith("yfinance=="))
    assert int(pin.split("==")[1].split(".")[0]) >= 1  # 0.2.x fails on every ticker

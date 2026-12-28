"""The risk gatekeeper must never substitute other stocks for missing holdings."""

from __future__ import annotations

import json
from unittest.mock import patch

import pytest

import scheduler
from sse_server import GatekeeperState


def _run(tmp_path, monkeypatch, content: str | None):
    monkeypatch.chdir(tmp_path)
    if content is not None:
        path = tmp_path / "data" / "portfolios" / "holdings_b.json"
        path.parent.mkdir(parents=True)
        path.write_text(content, encoding="utf-8")
    with (
        patch("risk.gatekeeper.run_gatekeeper", return_value=[]) as gate,
        patch("risk.gatekeeper.compute_portfolio_var", return_value=0.0),
        patch("risk.gatekeeper.check_sector_concentration", return_value=[]),
        patch("publisher.publish_gatekeeper_state") as state,
        patch("publisher.publish_event") as event,
        patch("notifier.send_message") as alert,
    ):
        scheduler._run_and_broadcast_gatekeeper()
    return gate, state, event, alert


@pytest.mark.parametrize("content", [None, "[]", "not json", "{}", '[{"qty": 1}]'])
def test_unusable_holdings_alerts_and_checks_nothing(tmp_path, monkeypatch, content):
    gate, state, event, alert = _run(tmp_path, monkeypatch, content)

    gate.assert_not_called()
    assert state.call_args.args[0] == []
    assert state.call_args.kwargs["holdings_error"]
    assert event.call_args.args[:2] == ("Risk Gatekeeper", "error")
    alert.assert_called_once()


def test_real_holdings_are_checked_without_alert(tmp_path, monkeypatch):
    gate, state, _, alert = _run(tmp_path, monkeypatch, json.dumps([{"tkr": "INFY"}]))

    gate.assert_called_once_with(["INFY"])
    assert state.call_args.kwargs["holdings_error"] == ""
    alert.assert_not_called()


def test_server_model_keeps_risk_alert_fields():
    """Undeclared fields are silently dropped before reaching the dashboard."""
    fields = {
        "var_95_1d": 1200.0,
        "auto_halt": True,
        "auto_halt_reason": "loss limit",
        "holdings_error": "missing",
    }
    dumped = GatekeeperState(rows=[], checked_at="09:15:00", **fields).model_dump()

    assert {k: dumped[k] for k in fields} == fields


def test_circuit_breaker_reports_missing_holdings(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with (
        patch("risk.gatekeeper.check_intraday_circuit_breaker") as check,
        patch("publisher.publish_event") as event,
    ):
        scheduler.job_intraday_circuit_breaker()

    check.assert_not_called()
    assert event.call_args.args[:2] == ("Intraday P&L Check", "error")

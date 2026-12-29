"""Access control and kill-switch guarantees."""

from __future__ import annotations

from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

import config
import sse_server
from execution import halt, router

TOKEN = "test-token"
AUTH = {"X-Internal-Token": TOKEN}


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(sse_server, "_INTERNAL_TOKEN", TOKEN)
    # no "with": the lifespan (DB, scheduler) is not needed here
    return TestClient(sse_server.app, base_url="http://localhost")


def _mutating_paths() -> list[str]:
    return sorted(
        {
            route.path.replace("{symbol}", "INFY").replace("{brief_date}", "2026-01-01")
            for route in sse_server.app.routes
            if "POST" in getattr(route, "methods", set())
        }
    )


@pytest.mark.parametrize("path", _mutating_paths() + ["/demo"])
def test_state_changing_routes_refuse_without_token(client, path):
    method = client.get if path == "/demo" else client.post
    with patch("sse_server.broadcast"):
        assert method(path).status_code == 403
        assert method(path, headers={"X-Internal-Token": "wrong"}).status_code == 403


def test_empty_token_lets_nobody_in(client, monkeypatch):
    monkeypatch.setattr(sse_server, "_INTERNAL_TOKEN", "")

    assert client.post("/halt", json={"armed": False}).status_code == 403


def test_server_refuses_to_start_without_token(client, monkeypatch):
    monkeypatch.setattr(sse_server, "_INTERNAL_TOKEN", "")

    with pytest.raises(RuntimeError, match="SSE_INTERNAL_TOKEN"):
        with client:
            pass


def test_foreign_host_header_is_refused(client):
    assert client.get("/health", headers={"host": "evil.example"}).status_code == 400


@pytest.mark.parametrize("live", [False, True])
def test_halted_router_rejects_orders(client, monkeypatch, live):
    monkeypatch.setattr(config, "EXECUTION_LIVE_ORDERS_ENABLED", live)
    assert client.post("/halt", json={"armed": True}, headers=AUTH).json()["armed"]

    order = router.OrderRequest("B", "INFY", 1, "BUY")
    with (
        patch("execution.kite_client.get_kite") as kite,
        patch("execution.router.get_paper_matcher") as paper,
        pytest.raises(router.TradingHalted),
    ):
        router.route_order(order)

    kite.assert_not_called()
    paper.assert_not_called()


def test_circuit_breaker_file_halts_and_resume_clears_it(client):
    halt.AUTO_HALT_PATH.write_text('{"armed": true, "reason": "loss limit"}')
    assert client.get("/halt").json() == {
        "armed": True,
        "source": "auto",
        "reason": "loss limit",
    }

    resumed = client.post("/halt", json={"armed": False}, headers=AUTH).json()

    assert resumed["armed"] is False
    assert not halt.is_halted()


def test_unreadable_halt_file_counts_as_halted():
    halt.MANUAL_HALT_PATH.write_text("not json")

    assert halt.is_halted()

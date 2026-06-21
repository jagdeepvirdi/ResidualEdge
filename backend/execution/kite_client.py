"""
Async Kite Connect client with Playwright TOTP login automation.

Responsibilities:
  - Drive the Zerodha Kite web login using headless Playwright + pyotp
  - Exchange the resulting request_token for an access_token
  - Persist the token to data/.kite_access_token for same-day reuse
  - Expose get_kite() which returns a configured KiteConnect instance
  - KiteTickerManager: auto-reconnecting WebSocket tick stream for live prices

SECURITY NOTES:
  - Credentials are read from env vars only (never hardcoded or logged in full)
  - config.mask_token() is used for all token logging
  - This module is NOT imported by any Strategy A code path (see router.py)
  - KiteTickerManager.on_ticks only calls the user callback when _connected is
    True — this prevents stale or partial ticks during a reconnect window from
    reaching the in-memory portfolio state.
"""

from __future__ import annotations

import asyncio
import logging
import os
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Callable, Optional
from urllib.parse import parse_qs, urlparse

import config
from config import mask_token

log = logging.getLogger(__name__)

_TOKEN_CACHE_PATH = Path("data/.kite_access_token")
_TOKEN_MAX_AGE_HOURS = 8


@dataclass
class KiteSession:
    api_key: str
    access_token: str
    refreshed_at: datetime

    def is_fresh(self) -> bool:
        return datetime.now() - self.refreshed_at < timedelta(
            hours=_TOKEN_MAX_AGE_HOURS
        )


_session: Optional[KiteSession] = None


def get_kite():
    """
    Return a KiteConnect instance wired with the current access_token.
    Raises RuntimeError if KITE_API_KEY or KITE_ACCESS_TOKEN are not set.
    """
    from kiteconnect import KiteConnect

    if not config.KITE_API_KEY:
        raise RuntimeError("KITE_API_KEY is not set in environment")
    if not config.KITE_ACCESS_TOKEN:
        raise RuntimeError(
            "KITE_ACCESS_TOKEN is not set. Run job_renew_access_token() first."
        )
    kite = KiteConnect(api_key=config.KITE_API_KEY)
    kite.set_access_token(config.KITE_ACCESS_TOKEN)
    return kite


def load_persisted_token() -> bool:
    """
    Load a token written by a previous renew_access_token() call.
    Returns True if a fresh token was loaded into config.KITE_ACCESS_TOKEN.
    """
    if not _TOKEN_CACHE_PATH.exists():
        return False
    try:
        mtime = datetime.fromtimestamp(_TOKEN_CACHE_PATH.stat().st_mtime)
        if datetime.now() - mtime > timedelta(hours=_TOKEN_MAX_AGE_HOURS):
            log.info(
                "Persisted Kite token is stale (>%dh), skipping", _TOKEN_MAX_AGE_HOURS
            )
            return False
        token = _TOKEN_CACHE_PATH.read_text().strip()
        if not token:
            return False
        config.KITE_ACCESS_TOKEN = token
        log.info("Loaded persisted Kite access_token: %s", mask_token(token))
        return True
    except OSError as exc:
        log.warning("Could not load persisted Kite token: %s", exc)
        return False


async def renew_access_token() -> str:
    """
    Full TOTP login → token exchange → persist.
    Updates config.KITE_ACCESS_TOKEN in-process and writes the token to disk.
    Returns the new access_token string.
    """
    global _session

    _validate_credentials()
    log.info("Starting TOTP login for user %s", os.getenv("KITE_USER_ID", ""))

    access_token = await asyncio.to_thread(
        _playwright_login,
        os.getenv("KITE_USER_ID", ""),
        os.getenv("KITE_PASSWORD", ""),
        os.getenv("KITE_TOTP_SECRET", ""),
        os.getenv("KITE_API_SECRET", ""),
    )

    # Persist and update in-process config
    _TOKEN_CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    _TOKEN_CACHE_PATH.write_text(access_token)
    config.KITE_ACCESS_TOKEN = access_token

    _session = KiteSession(
        api_key=config.KITE_API_KEY,
        access_token=access_token,
        refreshed_at=datetime.now(),
    )
    log.info("Kite access_token renewed: %s", mask_token(access_token))
    return access_token


def _validate_credentials() -> None:
    missing = [
        name
        for name, val in [
            ("KITE_USER_ID", os.getenv("KITE_USER_ID", "")),
            ("KITE_PASSWORD", os.getenv("KITE_PASSWORD", "")),
            ("KITE_TOTP_SECRET", os.getenv("KITE_TOTP_SECRET", "")),
            ("KITE_API_SECRET", os.getenv("KITE_API_SECRET", "")),
            ("KITE_API_KEY", config.KITE_API_KEY),
        ]
        if not val
    ]
    if missing:
        raise RuntimeError(
            f"TOTP login requires these env vars to be set: {', '.join(missing)}"
        )


class KiteTickerManager:
    """
    Wraps KiteTicker with auto-reconnect and SSE status event publishing.

    Portfolio state safety guarantee:
      - During a reconnect gap _connected is False; on_ticks silently drops
        incoming frames instead of calling the user callback.  This means the
        in-memory position/P&L objects are never updated with partial data while
        the WebSocket is mid-reconnect.  When _handle_connect fires again we
        re-subscribe and resume normal processing.

    Usage (called from the morning cron / lifespan after access_token is fresh):

        mgr = KiteTickerManager(
            on_tick=strategy_b_pipeline.on_tick,
            subscribed_tokens=[256265, 408065],   # Nifty 50 instrument tokens
        )
        mgr.start()
        # ... market hours ...
        mgr.stop()
    """

    _RECONNECT_MAX_TRIES: int = 50
    _RECONNECT_MAX_DELAY: int = 30  # seconds between retries (KiteConnect default is 5)

    def __init__(
        self,
        on_tick: Callable[[dict], None],
        subscribed_tokens: list[int],
    ) -> None:
        self._on_tick = on_tick
        self._tokens = subscribed_tokens
        self._ticker: object = None
        self._connected: bool = False

    def start(self) -> None:
        """Create and connect the KiteTicker (non-blocking — runs in its own thread)."""
        from kiteconnect import KiteTicker  # type: ignore[import]

        if not config.KITE_API_KEY:
            raise RuntimeError("KITE_API_KEY is not set — cannot start KiteTicker")
        if not config.KITE_ACCESS_TOKEN:
            raise RuntimeError(
                "KITE_ACCESS_TOKEN is not set — call renew_access_token() first"
            )

        ticker = KiteTicker(
            api_key=config.KITE_API_KEY,
            access_token=config.KITE_ACCESS_TOKEN,
            reconnect=True,
            reconnect_max_tries=self._RECONNECT_MAX_TRIES,
            reconnect_max_delay=self._RECONNECT_MAX_DELAY,
        )
        ticker.on_connect = self._handle_connect
        ticker.on_close = self._handle_close
        ticker.on_error = self._handle_error
        ticker.on_reconnect = self._handle_reconnect
        ticker.on_noreconnect = self._handle_noreconnect
        ticker.on_ticks = self._handle_ticks

        self._ticker = ticker
        ticker.connect(threaded=True)
        log.info(
            "KiteTickerManager: connect() called (threaded); waiting for on_connect"
        )

    def stop(self) -> None:
        """Gracefully close the WebSocket."""
        if self._ticker is not None:
            try:
                self._ticker.close()  # type: ignore[attr-defined]
                log.info("KiteTickerManager: stopped")
            except Exception as exc:
                log.warning("KiteTickerManager: error during close: %s", exc)
        self._connected = False
        _publish_ticker_status("disconnected", "KiteTickerManager stopped")

    # ------------------------------------------------------------------ handlers

    def _handle_connect(self, _ws: object, _response: object) -> None:
        self._connected = True
        log.info(
            "KiteTickerManager: WebSocket connected; subscribing %d tokens",
            len(self._tokens),
        )
        _publish_ticker_status("connected", f"Subscribed {len(self._tokens)} token(s)")
        if self._tokens and self._ticker is not None:
            ticker = self._ticker
            ticker.subscribe(self._tokens)  # type: ignore[attr-defined]
            ticker.set_mode(ticker.MODE_FULL, self._tokens)  # type: ignore[attr-defined]

    def _handle_close(self, _ws: object, code: object, reason: object) -> None:
        self._connected = False
        log.warning(
            "KiteTickerManager: WebSocket closed (code=%s, reason=%s)", code, reason
        )
        _publish_ticker_status("disconnected", f"code={code}")

    def _handle_error(self, _ws: object, code: object, reason: object) -> None:
        log.error(
            "KiteTickerManager: WebSocket error (code=%s, reason=%s)", code, reason
        )
        _publish_ticker_status("error", f"code={code}")

    def _handle_reconnect(self, _ws: object, attempts_count: int) -> None:
        self._connected = False
        log.warning(
            "KiteTickerManager: reconnecting (attempt %d/%d)",
            attempts_count,
            self._RECONNECT_MAX_TRIES,
        )
        _publish_ticker_status(
            "reconnecting", f"attempt {attempts_count}/{self._RECONNECT_MAX_TRIES}"
        )

    def _handle_noreconnect(self, _ws: object) -> None:
        self._connected = False
        log.critical(
            "KiteTickerManager: max reconnect attempts exhausted — manual restart required"
        )
        _publish_ticker_status(
            "error", "Max reconnect attempts exhausted — restart required"
        )

    def _handle_ticks(self, _ws: object, ticks: list[dict]) -> None:
        if not self._connected:
            # Reconnect window: silently drop frames to protect portfolio state
            return
        for tick in ticks:
            try:
                self._on_tick(tick)
            except Exception as exc:
                log.error(
                    "KiteTickerManager: error processing tick for token %s: %s",
                    tick.get("instrument_token"),
                    exc,
                )


def _publish_ticker_status(status: str, message: str) -> None:
    """Fire-and-forget SSE ticker_status event. Non-fatal if SSE server is down."""
    try:
        import publisher

        publisher.publish_ticker_status(status, message)
    except Exception as exc:
        log.debug("ticker_status publish skipped (SSE unavailable): %s", exc)


def _playwright_login(
    user_id: str,
    password: str,
    totp_secret: str,
    api_secret: str,
) -> str:
    """
    Synchronous Playwright TOTP flow.
    Runs inside asyncio.to_thread() so it doesn't block the event loop.
    """
    import pyotp
    from kiteconnect import KiteConnect
    from playwright.sync_api import sync_playwright

    kite = KiteConnect(api_key=config.KITE_API_KEY)
    login_url = kite.login_url()

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        try:
            page.goto(login_url, wait_until="networkidle")

            # Fill credentials
            page.fill('input[type="text"]', user_id)
            page.fill('input[type="password"]', password)
            page.click('button[type="submit"]')

            # Wait for TOTP input to appear
            page.wait_for_selector('input[type="number"]', timeout=20_000)
            totp_code = pyotp.TOTP(totp_secret).now()
            page.fill('input[type="number"]', totp_code)
            page.click('button[type="submit"]')

            # Wait for callback URL containing request_token
            page.wait_for_url("*request_token=*", timeout=20_000)
            callback_url = page.url
        finally:
            browser.close()

    # Extract request_token from the callback URL
    params = parse_qs(urlparse(callback_url).query)
    tokens = params.get("request_token", [])
    if not tokens:
        raise RuntimeError(f"request_token not found in callback URL: {callback_url!r}")
    request_token = tokens[0]
    log.info("Got request_token: %s", mask_token(request_token))

    # Exchange for access_token
    data = kite.generate_session(request_token, api_secret=api_secret)
    access_token: str = data["access_token"]
    return access_token

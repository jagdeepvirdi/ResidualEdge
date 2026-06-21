"""
Telegram notifier for ResidualEdge.

Sends alerts for:
  - Strategy B CNC live orders placed or exited  (notify_strategy_b_order)
  - Strategy E paper trade enters and exits       (notify_strategy_e_enter / _exit)
  - Brahma-AI score alerts                        (notify_brahma_alert)

Configuration:
  TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID in .env.
  If either is empty the notifier logs the message at INFO level and returns;
  no error is raised and no pipeline stage is blocked.

All sends are fire-and-forget via a background ThreadPoolExecutor so they
never block the calling pipeline thread.
"""
from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor

import config

log = logging.getLogger(__name__)

_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="tg_notify")

_TELEGRAM_API = "https://api.telegram.org/bot{token}/sendMessage"


def _send(text: str) -> None:
    """Blocking send — always called inside the executor thread."""
    token = config.TELEGRAM_BOT_TOKEN
    chat_id = config.TELEGRAM_CHAT_ID

    if not token or not chat_id:
        log.info("[NOTIFIER] Telegram not configured — log-only: %s", text[:120])
        return

    try:
        import httpx
        url = _TELEGRAM_API.format(token=token)
        resp = httpx.post(
            url,
            json={"chat_id": chat_id, "text": text, "parse_mode": "HTML"},
            timeout=8.0,
        )
        if resp.status_code != 200:
            log.warning("[NOTIFIER] Telegram API returned %d: %s", resp.status_code, resp.text[:200])
    except Exception as exc:
        log.warning("[NOTIFIER] Telegram send failed (non-fatal): %s", exc)


def send_message(text: str) -> None:
    """Fire-and-forget: submit text to the background executor."""
    _executor.submit(_send, text)


# ---------------------------------------------------------------------------
# Strategy B — live CNC order notifications
# ---------------------------------------------------------------------------

def notify_strategy_b_order(
    symbol: str,
    qty: int,
    transaction_type: str,
    price: float,
    order_id: str,
    status: str,
) -> None:
    """
    Called from execution/router.py after a live CNC order is placed or rejected.
    """
    emoji = "🟢" if transaction_type == "BUY" else "🔴"
    price_str = f"₹{price:,.2f}" if price > 0 else "MARKET"
    text = (
        f"{emoji} <b>STRATEGY B — {transaction_type}</b>\n"
        f"Symbol: <code>{symbol}</code>\n"
        f"Qty: {qty}  |  Price: {price_str}\n"
        f"Product: CNC DELIVERY\n"
        f"Status: {status}  |  Order ID: {order_id}"
    )
    send_message(text)


# ---------------------------------------------------------------------------
# Strategy E — paper trade notifications
# ---------------------------------------------------------------------------

def notify_strategy_e_enter(pair_id: str, z_score: float, side: str) -> None:
    """Called from strategy_e/paper_tracker.py on open_position success."""
    send_message(
        f"📊 <b>PAPER ENTER</b>: {pair_id}\n"
        f"Side: {side}  |  z = {z_score:+.2f}\n"
        f"<i>Strategy E — paper only, no real capital</i>"
    )


def notify_strategy_e_exit(pair_id: str, exit_reason: str, pnl_pct: float) -> None:
    """Called from strategy_e/paper_tracker.py on close_position success."""
    pnl_sign = "+" if pnl_pct >= 0 else ""
    emoji = "✅" if pnl_pct >= 0 else "❌"
    send_message(
        f"{emoji} <b>PAPER EXIT</b>: {pair_id}\n"
        f"Reason: {exit_reason}  |  P&L: {pnl_sign}{pnl_pct * 100:.2f}%\n"
        f"<i>Strategy E — paper only, no real capital</i>"
    )


# ---------------------------------------------------------------------------
# Strategy D — Brahma-AI score alerts
# ---------------------------------------------------------------------------

def notify_brahma_alert(symbol: str, alert_type: str, detail: str) -> None:
    """
    Called from strategy_d/scoring.py when:
      - order_book_cr grows > 30% vs prior filing
      - datacenter_exposure flips from False → True
    """
    emoji = "🏗️"
    send_message(
        f"{emoji} <b>BRAHMA ALERT</b>: {symbol}\n"
        f"Type: {alert_type}\n"
        f"Detail: {detail}\n"
        f"<i>Strategy D — read-only analytics, no orders</i>"
    )

"""
Saved halt state — the kill switch the order router actually obeys.

Two files: one written by the dashboard's kill switch, one by the intraday
circuit breaker. Either one halts. A file that cannot be read also halts.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime
from pathlib import Path

log = logging.getLogger(__name__)

_SIGNALS = Path(__file__).resolve().parents[1] / "data" / "signals"
MANUAL_HALT_PATH = _SIGNALS / "halt.json"
AUTO_HALT_PATH = _SIGNALS / "auto_halt.json"


def status() -> dict:
    """Return {"armed": bool, "source": "manual" | "auto" | "", "reason": str}."""
    for source, path in (("manual", MANUAL_HALT_PATH), ("auto", AUTO_HALT_PATH)):
        if not path.exists():
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            armed = bool(data["armed"])
            reason = str(data.get("reason", ""))
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
            log.error("Halt file %s unreadable — treating as halted: %s", path, exc)
            armed, reason = True, f"Halt file unreadable: {path.name}"
        if armed:
            return {"armed": True, "source": source, "reason": reason}
    return {"armed": False, "source": "", "reason": ""}


def is_halted() -> bool:
    return status()["armed"]


def arm(reason: str = "Manual kill switch") -> None:
    MANUAL_HALT_PATH.parent.mkdir(parents=True, exist_ok=True)
    MANUAL_HALT_PATH.write_text(
        json.dumps(
            {
                "armed": True,
                "reason": reason,
                "triggered_at": datetime.now().isoformat(),
            }
        ),
        encoding="utf-8",
    )
    log.warning("HALT armed — %s", reason)


def clear() -> None:
    """Resume: remove both the manual and the circuit-breaker halt."""
    MANUAL_HALT_PATH.unlink(missing_ok=True)
    AUTO_HALT_PATH.unlink(missing_ok=True)
    log.warning("HALT cleared")

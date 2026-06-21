"""
C-Phase 1 pipeline runner: builds the watchlist and emits SSE status events
to the Pipeline Monitor.

Triggered manually (Upstox token is refreshed daily by the user):
    python -m strategy_c.watchlist.pipeline
"""
from __future__ import annotations

import logging
from pathlib import Path

from publisher import publish_event
from strategy_c.watchlist.build_watchlist import build_watchlist

log = logging.getLogger(__name__)

STAGE = "Watchlist Load"


def run_watchlist_pipeline(output_path: Path | None = None) -> dict:
    """
    Download the Upstox instrument master, match symbols, write watchlist,
    and broadcast pipeline events.

    Returns the build summary dict from build_watchlist().
    Raises on download failure (error event also emitted to SSE).
    """
    publish_event(STAGE, "running", message="Downloading Upstox NSE instrument master")

    # Track progress so we can emit intermediate SSE updates
    _state: dict = {"n": 0}

    def _progress(i: int, total: int, sym: str) -> None:
        _state["n"] = i
        # Throttle: one SSE event per 25 symbols (avoids queue flooding)
        if i % 25 == 0 or i == total:
            publish_event(
                STAGE,
                "running",
                rows_processed=i,
                message=f"{sym}  ({i}/{total})",
            )

    try:
        summary = build_watchlist(output_path=output_path, progress_cb=_progress)

        result_msg = (
            f"matched={summary['matched']}  "
            f"unmatched={summary['unmatched']}  "
            f"stale_flagged={summary['stale_flagged']}"
        )
        if summary["unmatched_list"]:
            result_msg += "  |  missing: " + ", ".join(summary["unmatched_list"][:5])
            if len(summary["unmatched_list"]) > 5:
                result_msg += f" +{len(summary['unmatched_list']) - 5} more"

        # Validation: treat unmatched > 20% of seed as a warning, not hard failure
        validation = "pass"
        if summary["unmatched"] > summary["total"] * 0.20:
            validation = "warn — >20% unmatched; check Upstox token or URL"
            log.warning(
                "Watchlist validation: >20%% symbols unmatched. "
                "Ensure UPSTOX_ACCESS_TOKEN is set and the instrument master URL is reachable."
            )

        publish_event(
            STAGE,
            "done" if validation == "pass" else "error",
            rows_processed=summary["matched"],
            message=f"{result_msg}  [{validation}]",
        )
        return summary

    except Exception as exc:
        log.exception("Watchlist pipeline failed")
        publish_event(STAGE, "error", message=str(exc))
        raise


if __name__ == "__main__":
    import logging as _logging
    _logging.basicConfig(
        level=_logging.INFO,
        format="%(asctime)s  %(levelname)-8s  %(message)s",
    )
    run_watchlist_pipeline()

"""Yahoo leaves some history before 1 January of a split year unadjusted."""

from datetime import date

import pandas as pd
import pytest

from normalizer.corporate_actions import UNADJUSTED_BEFORE, repair_yahoo_splice


def _frame(closes):
    index = pd.to_datetime(["2023-12-28", "2023-12-29", "2024-01-01", "2024-01-02"])
    return pd.DataFrame(
        {"open": closes, "close": closes, "volume": [100, 100, 400, 400]}, index=index
    )


def test_earlier_rows_are_brought_onto_the_later_basis():
    out = repair_yahoo_splice(_frame([771.6, 769.6, 193.7, 192.9]), "CGCL")

    assert out["close"].tolist() == pytest.approx([192.9, 192.4, 193.7, 192.9])
    assert out["open"].tolist() == pytest.approx([192.9, 192.4, 193.7, 192.9])
    assert out["volume"].tolist() == [400, 400, 400, 400]


def test_nothing_changes_once_yahoo_fixes_its_data():
    frame = _frame([192.9, 192.4, 193.7, 192.9])
    pd.testing.assert_frame_equal(repair_yahoo_splice(frame, "CGCL"), frame)


def test_other_symbols_are_left_alone():
    frame = _frame([771.6, 769.6, 193.7, 192.9])
    pd.testing.assert_frame_equal(repair_yahoo_splice(frame, "RELIANCE"), frame)


def test_the_six_breaks_checked_against_nse_are_listed():
    assert UNADJUSTED_BEFORE == {
        "CGCL": (date(2024, 1, 1), 4.0),
        "CONCOR": (date(2025, 1, 1), 1.25),
        "GPIL": (date(2024, 1, 1), 5.0),
        "MOTILALOFS": (date(2024, 1, 1), 4.0),
        "PARAS": (date(2025, 1, 1), 2.0),
        "TRENT": (date(2026, 1, 1), 1.5),
    }

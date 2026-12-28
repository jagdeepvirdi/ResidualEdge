"""Migrations must run on Postgres as well as SQLite."""

from __future__ import annotations

import re
from pathlib import Path

VERSIONS = Path(__file__).resolve().parents[1] / "migrations" / "versions"


def test_no_integer_literals_for_boolean_columns():
    """SQLite accepts is_active = 0; Postgres rejects it."""
    offenders = [
        path.name
        for path in VERSIONS.glob("*.py")
        if re.search(r"is_active\s*=\s*[01]\b", path.read_text(encoding="utf-8"))
    ]

    assert offenders == []

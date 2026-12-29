"""The image must never contain secrets, holdings or databases."""

from pathlib import Path

import pytest

ROOT = Path(__file__).parents[2]


@pytest.mark.parametrize(
    "pattern",
    ["**/.env", "**/.env.*", "**/*.db", "**/data/portfolios", "**/*.local.*", ".git"],
)
def test_build_context_excludes(pattern):
    lines = (ROOT / ".dockerignore").read_text(encoding="utf-8").splitlines()
    assert pattern in lines

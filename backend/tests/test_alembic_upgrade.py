"""`alembic upgrade head` must work on an empty database, run as a command."""

import os
import shutil
import sqlite3
import subprocess
from pathlib import Path

import pytest

BACKEND = Path(__file__).parents[1]


@pytest.mark.skipif(not shutil.which("alembic"), reason="alembic not installed")
def test_upgrade_head_on_an_empty_database(tmp_path):
    db = tmp_path / "fresh.db"
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    env["DATABASE_URL"] = f"sqlite:///{db.as_posix()}"

    done = subprocess.run(
        [shutil.which("alembic"), "upgrade", "head"],
        cwd=BACKEND,
        env=env,
        capture_output=True,
        text=True,
    )

    assert done.returncode == 0, done.stderr[-2000:]
    with sqlite3.connect(db) as conn:
        assert conn.execute("select version_num from alembic_version").fetchone() == (
            "007",
        )

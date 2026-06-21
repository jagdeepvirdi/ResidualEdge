"""
Cross-database upsert helper.
Supports PostgreSQL (ON CONFLICT DO UPDATE) and SQLite (ON CONFLICT DO UPDATE via its dialect).

SQLite caps bind variables at 999 by default, so large batches are chunked automatically.
"""
from typing import Any

from sqlalchemy import Connection, Table

SQLITE_MAX_VARS = 999


def upsert_rows(
    conn: Connection,
    table: Table,
    rows: list[dict[str, Any]],
    conflict_cols: list[str],
    update_cols: list[str],
) -> int:
    if not rows:
        return 0

    dialect = conn.dialect.name

    if dialect == "postgresql":
        from sqlalchemy.dialects.postgresql import insert
        _upsert_chunk(conn, insert, table, rows, conflict_cols, update_cols)

    elif dialect == "sqlite":
        from sqlalchemy.dialects.sqlite import insert
        # SQLite: max 999 bind variables → chunk to avoid OperationalError
        n_cols = len(rows[0])
        chunk_size = max(1, SQLITE_MAX_VARS // n_cols)
        for i in range(0, len(rows), chunk_size):
            _upsert_chunk(conn, insert, table, rows[i : i + chunk_size],
                          conflict_cols, update_cols)
    else:
        raise ValueError(f"Unsupported dialect for upsert: {dialect}")

    return len(rows)


def _upsert_chunk(conn, insert_fn, table, rows, conflict_cols, update_cols):
    stmt = insert_fn(table).values(rows)
    stmt = stmt.on_conflict_do_update(
        index_elements=conflict_cols,
        set_={col: stmt.excluded[col] for col in update_cols},
    )
    conn.execute(stmt)

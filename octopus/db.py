import os
from contextlib import contextmanager
from pathlib import Path

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

SCHEMA = Path(__file__).with_name("schema.sql")


def dsn() -> str:
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise SystemExit("DATABASE_URL is not set")
    return url


@contextmanager
def connect():
    with psycopg.connect(dsn(), row_factory=dict_row, autocommit=False) as conn:
        conn.execute("set search_path to octo, public")
        yield conn


def migrate():
    with psycopg.connect(dsn(), autocommit=True) as conn:
        conn.execute(SCHEMA.read_text())


def start_run(conn, kind, theme_id=None, source_id=None) -> int:
    row = conn.execute(
        "insert into runs(kind, theme_id, source_id) values (%s,%s,%s) returning id",
        (kind, theme_id, source_id),
    ).fetchone()
    conn.commit()
    return row["id"]


def finish_run(conn, run_id, status, stats=None, log=None):
    conn.execute(
        "update runs set finished_at=now(), status=%s, stats=%s, log=%s where id=%s",
        (status, Jsonb(stats or {}), (log or "")[-20000:], run_id),
    )
    conn.commit()


__all__ = ["connect", "migrate", "start_run", "finish_run", "Jsonb"]

"""Optional sqlite-vec support. Everything degrades to 'no vectors' if the extension can't load."""
from __future__ import annotations

import sqlite3
import struct


def load_vec(conn: sqlite3.Connection) -> bool:
    try:
        import sqlite_vec

        conn.enable_load_extension(True)
        sqlite_vec.load(conn)
        conn.enable_load_extension(False)
        return True
    except (ImportError, AttributeError, sqlite3.OperationalError):
        return False


def pack(vec: list[float]) -> bytes:
    return struct.pack(f"{len(vec)}f", *vec)


def ensure_table(conn: sqlite3.Connection, dims: int) -> None:
    row = conn.execute("SELECT value FROM meta WHERE key='vec_dims'").fetchone()
    if row and int(row[0]) != dims:
        raise ValueError(f"index has {row[0]} dims, got {dims}; a different embedding model needs a new db/table")
    conn.execute(f"CREATE VIRTUAL TABLE IF NOT EXISTS vec_documents USING vec0(embedding float[{dims}])")
    conn.execute("INSERT OR REPLACE INTO meta VALUES ('vec_dims', ?)", (str(dims),))


def add(conn: sqlite3.Connection, doc_id: int, vec: list[float]) -> None:
    ensure_table(conn, len(vec))
    conn.execute("INSERT OR REPLACE INTO vec_documents(rowid, embedding) VALUES (?, ?)", (doc_id, pack(vec)))


def nearest(conn: sqlite3.Connection, vec: list[float], k: int = 10) -> list[tuple[int, float]]:
    ensure_table(conn, len(vec))
    q = "SELECT rowid, distance FROM vec_documents WHERE embedding MATCH ? AND k = ? ORDER BY distance"
    return [(r[0], r[1]) for r in conn.execute(q, (pack(vec), k))]

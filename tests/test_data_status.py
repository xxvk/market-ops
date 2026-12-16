import sqlite3
from pathlib import Path

from cli.data_status_cmds import db_summary, stooq_summary

SCHEMA = Path(__file__).resolve().parent.parent / "storage" / "schema.sql"


def test_db_summary_counts_and_groups_without_naming_tickers(tmp_path):
    path = tmp_path / "m.db"
    con = sqlite3.connect(path)
    con.executescript(SCHEMA.read_text())
    con.execute("INSERT INTO documents (sha256, source, kind, fetched_at, known_at, tickers) "
                "VALUES ('a', 'feed:x', 'late', '2026-01-02', '2026-01-02T00:00:00Z', 'SECRETCO')")
    con.execute("INSERT INTO bars_daily VALUES ('SECRETCO', 1, '2026-01-02', 1, 1, 1, 1, 1)")
    con.commit()
    con.close()
    text = "\n".join(db_summary(path))
    assert "feed:*" in text and "late" in text and "2026-01-02 .. 2026-01-02" in text and "SECRETCO" not in text


def test_stooq_summary_of_an_empty_folder(tmp_path):
    assert [line.split()[-2] for line in stooq_summary(tmp_path)] == ["0", "0", "0"]

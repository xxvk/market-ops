"""Earnings and insider-trade tables (mixed into SqliteStore)."""
from __future__ import annotations

import sqlite3
from typing import Iterable


class CompanyEventsTable:
    conn: sqlite3.Connection

    def add_earnings(self, rows: Iterable[tuple]) -> int:
        """rows: (symbol, at_utc, estimate, actual, surprise_pct). Later fetches overwrite (an estimate becomes actual)."""
        with self.conn:
            cur = self.conn.executemany("INSERT OR REPLACE INTO earnings VALUES (?,?,?,?,?)", list(rows))
        return max(cur.rowcount, 0)

    def add_insider_trades(self, rows: Iterable[tuple]) -> int:
        """rows: (symbol, date, insider, relation, kind, ownership, shares, price, held); duplicates are ignored."""
        with self.conn:
            cur = self.conn.executemany("INSERT OR IGNORE INTO insider_trades VALUES (?,?,?,?,?,?,?,?,?)", list(rows))
        return max(cur.rowcount, 0)

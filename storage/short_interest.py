"""The short_interest table (mixed into SqliteStore, kept apart to stay under the line limit)."""
from __future__ import annotations

import sqlite3
from typing import Iterable


class ShortInterestTable:
    conn: sqlite3.Connection

    def add_short_interest(self, rows: Iterable[tuple]) -> int:
        """rows: (symbol, settlement, shares, previous, adv, days_to_cover, change_pct, split); revisions overwrite."""
        with self.conn:
            cur = self.conn.executemany("INSERT OR REPLACE INTO short_interest VALUES (?,?,?,?,?,?,?,?)", list(rows))
        return max(cur.rowcount, 0)

    def short_interest(self, symbols: list[str]) -> list[tuple]:
        out = []
        for i in range(0, len(symbols), 500):
            part = symbols[i:i + 500]
            q = f"SELECT * FROM short_interest WHERE symbol IN ({','.join('?' * len(part))})"
            out += self.conn.execute(q, part).fetchall()
        return out

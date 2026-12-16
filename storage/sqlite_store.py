"""Default local store: one SQLite file, stdlib only (sqlite-vec optional for embeddings)."""
from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

from storage import vectors
from storage.company_events import CompanyEventsTable
from storage.short_interest import ShortInterestTable
from weighting.model import PRIVATE_DIR

SCHEMA = Path(__file__).with_name("schema.sql")
SCHEMA_VERSION = "1"


def default_db_path() -> Path:
    """$MARKET_OPS_DB, else private/data/market-ops.db (gitignored, iCloud-synced)."""
    return Path(os.environ.get("MARKET_OPS_DB", PRIVATE_DIR / "data" / "market-ops.db"))


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class SqliteStore(ShortInterestTable, CompanyEventsTable):
    def __init__(self, path: Path | str | None = None, use_vec: bool = True):
        self.path = Path(path) if path else default_db_path()
        if str(self.path) != ":memory:":
            self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.path)
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.executescript(SCHEMA.read_text())
        self.conn.execute("INSERT OR IGNORE INTO meta VALUES ('schema_version', ?)", (SCHEMA_VERSION,))
        cols = {r[1] for r in self.conn.execute("PRAGMA table_info(documents)")}
        if "known_at" not in cols:  # databases created before known_at existed
            self.conn.execute("ALTER TABLE documents ADD COLUMN known_at TEXT")
        self.has_vec = vectors.load_vec(self.conn) if use_vec else False
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()

    def add_documents(self, docs: Iterable[dict]) -> int:
        n = 0
        with self.conn:
            for d in docs:
                cur = self.conn.execute(
                    "INSERT OR IGNORE INTO documents(sha256,source,kind,url,title,snippet,published_at,fetched_at,tickers,body_path,known_at)"
                    " VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                    (d["sha256"], d["source"], d.get("kind", "news"), d.get("url"), d.get("title"), d.get("snippet"),
                     d.get("published_at"), fetched := d.get("fetched_at", _now()), d.get("tickers"), d.get("body_path"),
                     d.get("known_at") or fetched))
                n += cur.rowcount
        return n

    def documents(self, kinds: tuple[str, ...] = ("news", "archive", "tweet"), source: str | None = None) -> list[dict]:
        """Documents with a usable `known_at`. kind 'late' (seen long after publication) is excluded by default."""
        marks = ",".join("?" * len(kinds))
        q = (f"SELECT source,kind,url,title,published_at,known_at,tickers,snippet FROM documents WHERE kind IN ({marks})"
             + (" AND source=?" if source else "") + " ORDER BY known_at")
        keys = ("source", "kind", "url", "title", "published_at", "known_at", "tickers", "snippet")
        return [dict(zip(keys, r)) for r in self.conn.execute(q, (*kinds, *([source] if source else [])))]

    def last_seen(self, source: str) -> str | None:
        return self.conn.execute("SELECT MAX(fetched_at) FROM documents WHERE source=?", (source,)).fetchone()[0]

    def add_embedding(self, sha256: str, vec: list[float]) -> None:
        if not self.has_vec:
            raise RuntimeError("sqlite-vec not available: pip install 'market-ops[vec]' on a Python that allows extensions")
        row = self.conn.execute("SELECT id FROM documents WHERE sha256=?", (sha256,)).fetchone()
        if row is None:
            raise KeyError(sha256)
        with self.conn:
            vectors.add(self.conn, row[0], vec)

    def similar(self, vec: list[float], k: int = 10) -> list[dict]:
        if not self.has_vec:
            raise RuntimeError("sqlite-vec not available")
        out = []
        for doc_id, dist in vectors.nearest(self.conn, vec, k):
            title, src, ts = self.conn.execute("SELECT title,source,published_at FROM documents WHERE id=?", (doc_id,)).fetchone()
            out.append({"id": doc_id, "distance": dist, "title": title, "source": src, "published_at": ts})
        return out

    def add_signals(self, rows: Iterable[dict]) -> int:
        n = 0
        with self.conn:
            for r in rows:
                cur = self.conn.execute(
                    "INSERT OR REPLACE INTO signals VALUES (?,?,?,?,?,?)",
                    (r["source"], r["domain"], r["ticker"], r["ts"], r["score"], r.get("event_id", "")))
                n += cur.rowcount
        return n

    def signals(self, ticker: str, start: str, end: str) -> list[dict]:
        q = "SELECT source,domain,ticker,ts,score,event_id FROM signals WHERE ticker=? AND ts>=? AND ts<? ORDER BY ts"
        keys = ("source", "domain", "ticker", "ts", "score", "event_id")
        return [dict(zip(keys, r)) for r in self.conn.execute(q, (ticker, start, end))]

    def add_pm_market(self, market: dict, prices: Iterable[tuple[str, float]]) -> None:
        with self.conn:
            old = self.conn.execute("SELECT query FROM pm_markets WHERE token=?", (market["token"],)).fetchone()
            queries = {q for q in ((old[0] if old else None) or "").split("|") + [market.get("query") or ""] if q}
            market = {**market, "query": "|".join(sorted(queries))}
            self.conn.execute(
                "INSERT OR REPLACE INTO pm_markets VALUES (?,?,?,?,?,?,?)",
                (market["token"], market.get("question"), market.get("query"), market.get("start"),
                 market.get("end"), market.get("volume"), int(bool(market.get("closed")))))
            self.conn.executemany("INSERT OR REPLACE INTO pm_prices VALUES (?,?,?)",
                                  [(market["token"], ts, p) for ts, p in prices])

    def pm_markets(self, query: str) -> list[dict]:
        """Markets matched by one search query (a market can match several)."""
        q = ("SELECT token,question,start,end,volume,closed FROM pm_markets "
             "WHERE instr('|' || query || '|', '|' || ? || '|') > 0")
        keys = ("token", "question", "start", "end", "volume", "closed")
        return [dict(zip(keys, r)) for r in self.conn.execute(q, (query,))]

    def pm_prices(self, token: str) -> list[tuple[str, float]]:
        return [(r[0], r[1]) for r in self.conn.execute("SELECT ts,p FROM pm_prices WHERE token=? ORDER BY ts", (token,))]

    def add_bars(self, symbol: str, interval: str, rows: Iterable[tuple]) -> int:
        """rows: (ts_utc_iso, open, high, low, close, volume). Existing bars are kept (first write wins)."""
        with self.conn:
            cur = self.conn.executemany(
                "INSERT OR IGNORE INTO bars_intraday VALUES (?,?,?,?,?,?,?,?)",
                [(symbol, interval, *r) for r in rows])
        return cur.rowcount

    def bar_range(self, symbol: str, interval: str) -> tuple[str | None, str | None, int]:
        return self.conn.execute(
            "SELECT MIN(ts), MAX(ts), COUNT(*) FROM bars_intraday WHERE symbol=? AND interval=?", (symbol, interval)).fetchone()

    def bars(self, symbol: str, interval: str, start: str = "", end: str = "9999") -> list[tuple]:
        q = ("SELECT ts,open,high,low,close,volume FROM bars_intraday "
             "WHERE symbol=? AND interval=? AND ts>=? AND ts<? ORDER BY ts")
        return self.conn.execute(q, (symbol, interval, start, end)).fetchall()

    def add_daily(self, symbol: str, adj: bool, rows: Iterable[tuple], start: str, end: str) -> None:
        """rows: (date, open, high, low, close, volume); records that [start, end] was fetched for this symbol."""
        with self.conn:
            self.conn.executemany("INSERT OR REPLACE INTO bars_daily VALUES (?,?,?,?,?,?,?,?)",
                                  [(symbol, int(adj), *r) for r in rows])
            self.conn.execute("INSERT OR REPLACE INTO bars_daily_cover VALUES (?,?,?,?,?)", (symbol, int(adj), start, end, _now()))

    def daily_covered(self, symbol: str, adj: bool, start: str, end: str) -> bool:
        q = "SELECT 1 FROM bars_daily_cover WHERE symbol=? AND adj=? AND start<=? AND end>=? LIMIT 1"
        return self.conn.execute(q, (symbol, int(adj), start, end)).fetchone() is not None

    def daily(self, symbol: str, adj: bool, start: str, end: str) -> list[tuple]:
        q = ("SELECT date,open,high,low,close,volume FROM bars_daily "
             "WHERE symbol=? AND adj=? AND date>=? AND date<? ORDER BY date")
        return self.conn.execute(q, (symbol, int(adj), start, end)).fetchall()

    def add_filings(self, ticker: str, rows: Iterable[tuple[str, str, str]]) -> int:
        with self.conn:
            cur = self.conn.executemany("INSERT OR IGNORE INTO filings VALUES (?,?,?,?)", [(ticker, *r) for r in rows])
        return cur.rowcount

    def add_news_daily(self, query: str, rows: Iterable[tuple[str, float, float]]) -> int:
        with self.conn:
            cur = self.conn.executemany("INSERT OR REPLACE INTO news_daily VALUES (?,?,?,?)", [(query, *r) for r in rows])
        return cur.rowcount

    def add_macro(self, series: str, rows: Iterable[tuple[str, float]]) -> int:
        with self.conn:
            cur = self.conn.executemany("INSERT OR REPLACE INTO macro_series VALUES (?,?,?)", [(series, *r) for r in rows])
        return cur.rowcount

    def macro(self, series: str) -> list[tuple[str, float]]:
        return self.conn.execute("SELECT date,value FROM macro_series WHERE series=? ORDER BY date", (series,)).fetchall()

    def save_report(self, name: str, kind: str, payload: dict) -> None:
        with self.conn:
            self.conn.execute("INSERT OR REPLACE INTO reports VALUES (?,?,?,?)", (name, kind, _now(), json.dumps(payload)))

    def stats(self) -> dict:
        tables = ("documents", "signals", "pm_markets", "pm_prices", "bars_intraday", "bars_daily", "filings",
                  "news_daily", "macro_series", "short_interest", "earnings",
                  "insider_trades", "reports")
        out = {t: self.conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in tables}
        if not self.has_vec:
            out["vectors"] = "n/a"
        else:
            out["vectors"] = self.conn.execute("SELECT COUNT(*) FROM vec_documents").fetchone()[0] if self._vec_table() else 0
        return out

    def _vec_table(self) -> bool:
        return self.conn.execute("SELECT 1 FROM sqlite_master WHERE name='vec_documents'").fetchone() is not None

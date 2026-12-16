"""`data-status`: what is on disk RIGHT NOW. Coverage numbers live here, not in docs/DATA.md, so they cannot go stale.
Read-only, no network, and it never prints a ticker, a holding or a watchlist name."""
from __future__ import annotations

import sqlite3
from pathlib import Path

from ingestion import stooq

# table -> the column that says how far it reaches
TABLES = {"documents": "known_at", "bars_daily": "date", "bars_intraday": "ts", "earnings": "at", "insider_trades": "date",
          "short_interest": "settlement", "macro_series": "date", "news_daily": "date", "filings": "filing_date",
          "pm_markets": None, "pm_prices": "ts", "signals": "ts", "reports": "created_at"}


def db_summary(path: Path) -> list[str]:
    """One line per table (rows, first..last), then documents by source family and kind."""
    con = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)
    try:
        have = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        out, empty = [], []
        for table, col in TABLES.items():
            if table not in have:
                continue
            span = f", min({col}), max({col})" if col else ""
            row = con.execute(f"SELECT count(*){span} FROM {table}").fetchone()
            if not row[0]:
                empty.append(table)
                continue
            reach = f"{str(row[1])[:10]} .. {str(row[2])[:10]}" if col else ""
            out.append(f"  {table:15}{row[0]:>9}  {reach}")
        if empty:
            out.append(f"  empty: {', '.join(empty)}")
        if "documents" in have and "documents" not in empty:
            out.append("  documents by source family and kind (rows, last known_at):")
            q = ("SELECT CASE WHEN instr(source, ':') THEN substr(source, 1, instr(source, ':')) || '*' ELSE source END AS fam, "
                 "kind, count(*), max(known_at) FROM documents GROUP BY fam, kind ORDER BY fam, kind")
            out += [f"    {fam:18}{kind:10}{n:>7}  {str(last)[:10]}" for fam, kind, n, last in con.execute(q)]
        return out
    finally:
        con.close()


def stooq_summary(folder: Path = stooq.FOLDER) -> list[str]:
    """Series per interval, and the last bar of one US and one HK reference name (to see how old the download is)."""
    out = []
    for interval in stooq.INTERVALS:
        files = stooq.index(folder, interval)
        lasts = []
        for name in ("aapl.us", "0700.hk"):
            if name in files:
                bars = stooq.read(files[name], "1900-01-01")
                if len(bars):
                    lasts.append(f"{name} {bars.index[0].date()} .. {bars.index[-1].date()}")
        out.append(f"  {interval:8}{len(files):>7} series  {'; '.join(lasts)}")
    return out


def data_status() -> None:
    from research import universe
    from storage import SqliteStore

    for label, path in (("main database", Path(SqliteStore(use_vec=False).path)), ("research universe", universe.DB_PATH)):
        print(f"{label}: {path.name}" + ("" if path.exists() else " (missing)"))
        if path.exists():
            print("\n".join(db_summary(path)))
    print("stooq archives (hand-downloaded):")
    print("\n".join(stooq_summary()))
    ledger = universe.DB_PATH.parent / "pplx_ledger.jsonl"
    print(f"perplexity ledger: {sum(1 for _ in ledger.open()) if ledger.exists() else 0} entries")
    print("meaning and limits of each source: docs/DATA.md")

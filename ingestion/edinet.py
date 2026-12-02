"""Japan EDINET API v2 (FSA): statutory filings. Free, but needs an API key (Subscription-Key) that only the user can register
(account + SMS MFA, see docs/SOURCES.md). Set MARKET_OPS_EDINET_KEY or put it in private/.env. Code is tested offline only.

documents.json?date=D lists every filing processed that day. We keep those whose 5-digit secCode matches a watchlist JP symbol
(8035.T -> 80350). known_at = submitDateTime (JST). Same-day data refreshes about every minute from 08:30 JST; past dates are final
after midnight JST. The API publishes no rate cap, so we ask for one date per request, 1.5 s apart."""
from __future__ import annotations

import hashlib
from datetime import date, datetime, timedelta, timezone
from typing import Callable

from storage.base import Store

URL = "https://api.edinet-fsa.go.jp/api/v2/documents.json"
JST = timezone(timedelta(hours=9))
JsonGet = Callable[[str, dict], dict]


DOC_TYPES = {"120": "securities_report", "140": "quarterly_report", "160": "semiannual_report", "180": "extraordinary_report",
             "350": "large_holding_change"}  # other codes keep their number: doc<code>


def sec_code(symbol: str) -> str:
    return symbol.split(".")[0].upper().ljust(5, "0")  # 8035.T -> 80350; 285A.T -> 285A0


def fetch_day(get: JsonGet, day: date, key: str) -> list[dict]:
    return get(URL, {"date": day.isoformat(), "type": 2, "Subscription-Key": key}).get("results") or []


def to_docs(rows: list[dict], by_code: dict[str, str], now: str) -> list[dict]:
    docs = []
    for r in rows:
        sym = by_code.get(str(r.get("secCode") or ""))
        if not sym or not r.get("submitDateTime"):
            continue
        ts = datetime.strptime(r["submitDateTime"], "%Y-%m-%d %H:%M").replace(tzinfo=JST).astimezone(timezone.utc)
        title = f"{r.get('filerName', '')} docType {r.get('docTypeCode', '')} {r.get('docDescription') or ''}".strip()
        docs.append({"sha256": hashlib.sha256(f"filing:edinet|{r['docID']}".encode()).hexdigest(), "source": "filing:edinet",
                     "kind": "archive", "url": f"https://disclosure2.edinet-fsa.go.jp/api/v2/documents/{r['docID']}",
                     "title": title[:300], "snippet": DOC_TYPES.get(str(r.get("docTypeCode")), f"doc{r.get('docTypeCode')}"), "published_at": ts.strftime("%Y-%m-%dT%H:%M:%SZ"), "fetched_at": now,
                     "known_at": ts.strftime("%Y-%m-%dT%H:%M:%SZ"), "tickers": sym})
    return docs


def sync_days(store: Store, get: JsonGet, key: str, symbols: list[str], start: date, end: date, now: datetime | None = None) -> dict:
    by_code = {sec_code(s): s for s in symbols}
    now_s = (now or datetime.now(timezone.utc)).strftime("%Y-%m-%dT%H:%M:%SZ")
    found = added = 0
    for i in range((end - start).days + 1):
        docs = to_docs(fetch_day(get, start + timedelta(days=i), key), by_code, now_s)
        found, added = found + len(docs), added + store.add_documents(docs)
    return {"days": (end - start).days + 1, "found": found, "added": added}


def load_key() -> str | None:
    """EDINET key lookup: env MARKET_OPS_EDINET_KEY, then the macOS Keychain item `market-ops-edinet-key`, then private/.env."""
    import os
    import subprocess

    if os.environ.get("MARKET_OPS_EDINET_KEY"):
        return os.environ["MARKET_OPS_EDINET_KEY"]
    try:
        p = subprocess.run(["security", "find-generic-password", "-s", "market-ops-edinet-key", "-w"],
                           capture_output=True, text=True, timeout=10)
        if p.returncode == 0 and p.stdout.strip():
            return p.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        pass
    from weighting.model import PRIVATE_DIR

    env = PRIVATE_DIR / ".env"
    if env.exists():
        for line in env.read_text().splitlines():
            if line.startswith("MARKET_OPS_EDINET_KEY="):
                return line.split("=", 1)[1].strip().strip("'\"") or None
    return None

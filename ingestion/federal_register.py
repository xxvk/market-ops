"""Federal Register API (free, no key, full history): rules from an agency, e.g. BIS export controls.

Archive documents get known_at = publication morning (06:00 New York), so they are usable on that session."""
from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from typing import Callable

from ingestion.feeds import strip_html
from ingestion.ticker_rules import tickers_for
from storage.base import Store

URL = "https://www.federalregister.gov/api/v1/documents.json"
FIELDS = ["title", "document_number", "publication_date", "html_url", "type", "abstract"]
JsonGetter = Callable[[str, dict], dict]


def fetch_documents(agency: str, start: str, get: JsonGetter, types: tuple[str, ...] = ("RULE",)) -> list[dict]:
    params = {"conditions[agencies][]": agency, "conditions[publication_date][gte]": start,
              "conditions[type][]": list(types), "per_page": 1000, "order": "oldest", "fields[]": FIELDS}
    out, url = [], URL
    while url:
        page = get(url, params)
        out += page.get("results", [])
        url, params = page.get("next_page_url"), None  # next_page_url already carries the query
    return out


def sync_archive(store: Store, cfg: dict, get: JsonGetter, rules: dict, start: str = "2018-01-01") -> dict:
    source = f"archive:{cfg['name']}"
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    docs = []
    for d in fetch_documents(cfg["agency"], start, get, tuple(cfg.get("types", ["RULE"]))):
        text = f"{d['title']} {d.get('abstract') or ''}"
        docs.append({"sha256": hashlib.sha256(f"{source}|{d['document_number']}".encode()).hexdigest(), "source": source,
                     "kind": "archive", "url": d.get("html_url"), "title": d["title"], "snippet": strip_html(d.get("abstract") or ""),
                     "published_at": d["publication_date"], "fetched_at": now,
                     "known_at": f"{d['publication_date']}T11:00:00Z",
                     "tickers": ",".join(tickers_for(text, rules, cfg.get("tickers", ())))})
    return {"archive": cfg["name"], "documents": len(docs), "added": store.add_documents(docs)}

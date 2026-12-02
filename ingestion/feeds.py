"""RSS / Atom collector. Forward-collected items get `known_at` = when WE first saw them, never the publisher's
claimed time; items seen long after publication are stored as kind 'late' and left out of event studies."""
from __future__ import annotations

import hashlib
import re
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from typing import Callable

from ingestion.ticker_rules import tickers_for
from storage.base import Store

UA = "market-ops research (https://github.com/xxvk/market-ops)"
Getter = Callable[[str], str]


def http_text_getter(min_interval: float = 1.0) -> Getter:
    import requests

    last = [0.0]

    def get(url: str) -> str:
        time.sleep(max(0.0, last[0] + min_interval - time.time()))
        last[0] = time.time()
        r = requests.get(url, timeout=30, headers={"User-Agent": UA})
        r.raise_for_status()
        return r.text

    return get


def http_json_getter(min_interval: float = 0.5) -> Callable[[str, dict], dict]:
    """GET -> JSON with our descriptive User-Agent (some sites stall requests that carry a bare tool name)."""
    import requests

    last = [0.0]

    def get(url: str, params: dict | None = None) -> dict:
        time.sleep(max(0.0, last[0] + min_interval - time.time()))
        last[0] = time.time()
        r = requests.get(url, params=params, timeout=60, headers={"User-Agent": UA})
        r.raise_for_status()
        return r.json()

    return get


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _text(el: ET.Element | None) -> str:
    return (el.text or "").strip() if el is not None else ""


def _first(kids: dict, *names: str) -> ET.Element | None:
    """First present child. Explicit None test: a childless Element is falsy, so `a or b` would skip it."""
    return next((kids[n] for n in names if kids.get(n) is not None), None)


def _parse_time(s: str) -> str | None:
    s = s.strip()
    if not s:
        return None
    try:
        dt = parsedate_to_datetime(s)  # RSS: RFC 822
    except (TypeError, ValueError):
        try:
            dt = datetime.fromisoformat(s.replace("Z", "+00:00"))  # Atom: ISO 8601
        except ValueError:
            return None
    dt = dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def strip_html(s: str, limit: int = 300) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s or "")).strip()[:limit]


def parse_feed(xml_text: str) -> list[dict]:
    """Items of an RSS 2.0 or Atom feed: title, link, guid, published (UTC ISO or None), summary."""
    root = ET.fromstring(xml_text)
    out = []
    for item in root.iter():
        if _local(item.tag) not in ("item", "entry"):
            continue
        kids = {_local(c.tag): c for c in item if _local(c.tag) not in ("link",)}
        link = next((c.get("href") or _text(c) for c in item if _local(c.tag) == "link" and (c.get("href") or _text(c))), "")
        out.append({
            "title": _text(kids.get("title")), "link": link, "guid": _text(_first(kids, "guid", "id")),
            "published": _parse_time(_text(_first(kids, "pubDate", "published", "updated"))),
            "summary": strip_html(_text(_first(kids, "description", "summary", "content"))),
        })
    return out


def sync_feed(store: Store, cfg: dict, get: Getter, rules: dict, now: datetime | None = None, late_hours: float = 30.0) -> dict:
    now = now or datetime.now(timezone.utc)
    seen_at = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    items = parse_feed(get(cfg["url"]))
    source = f"feed:{cfg['name']}"
    docs, late = [], 0
    for it in items:
        key = it["guid"] or it["link"] or it["title"]
        if not key:
            continue
        pub = it["published"]
        is_late = bool(pub) and datetime.fromisoformat(pub.replace("Z", "+00:00")) < now - timedelta(hours=late_hours)
        late += is_late
        docs.append({"sha256": hashlib.sha256(f"{source}|{key}".encode()).hexdigest(), "source": source,
                     "kind": "late" if is_late or not pub else "news", "url": it["link"], "title": it["title"],
                     "snippet": it["summary"], "published_at": pub, "fetched_at": seen_at, "known_at": seen_at,
                     "tickers": ",".join(tickers_for(f"{it['title']} {it['summary']}", rules, cfg.get("tickers", ())))})
    added = store.add_documents(docs)
    return {"feed": cfg["name"], "items": len(items), "added": added, "late": late}

"""English Wikipedia daily pageviews (free, no key, from 2015-07) as an attention series, stored in macro_series."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Callable
from urllib.parse import quote

import pandas as pd

from storage.base import Store

BASE = "https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/en.wikipedia/all-access/user/{t}/daily/{a}/{b}"
JsonGetter = Callable[[str, dict], dict]


def series_name(title: str) -> str:
    return f"wiki:{title}"


def sync_title(store: Store, title: str, get: JsonGetter, start: str = "2018-01-01", today: date | None = None) -> int:
    """Fetch only the days not stored yet (the API lags about a day, so yesterday is the newest complete day)."""
    last = store.macro(series_name(title))
    first = date.fromisoformat(last[-1][0]) + timedelta(days=1) if last else date.fromisoformat(start)
    stop = (today or datetime.now(timezone.utc).date()) - timedelta(days=1)
    if first > stop:
        return 0
    url = BASE.format(t=quote(title.replace(" ", "_"), safe=""), a=first.strftime("%Y%m%d"), b=stop.strftime("%Y%m%d"))
    items = get(url, {}).get("items", [])
    return store.add_macro(series_name(title), [(f"{i['timestamp'][:4]}-{i['timestamp'][4:6]}-{i['timestamp'][6:8]}", float(i["views"])) for i in items])


def views(store: Store, title: str) -> pd.Series:
    rows = store.macro(series_name(title))
    return pd.Series([v for _, v in rows], index=pd.to_datetime([d for d, _ in rows]), dtype=float)

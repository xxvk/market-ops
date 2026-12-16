"""FINRA consolidated short interest (public API, no key). One row per symbol per settlement date, mid-month and
month-end, from late 2017.

Lookahead: FINRA publishes on the 7th or 8th business day after the settlement date
(finra.org/filing-reporting/regulatory-filing-systems/short-interest). We treat a figure as known only from the
10th business day after settlement, on the safe side."""
from __future__ import annotations

import time
from typing import Callable

import pandas as pd

from storage.base import Store

URL = "https://api.finra.org/data/group/otcMarket/name/consolidatedShortInterest"
PAGE, PUBLICATION_LAG_BDAYS = 5000, 10
Post = Callable[[str, dict], list]


def http_post(min_interval: float = 0.5) -> Post:
    import requests

    last = [0.0]

    def post(url: str, body: dict) -> list:
        time.sleep(max(0.0, last[0] + min_interval - time.time()))
        last[0] = time.time()
        r = requests.post(url, json=body, timeout=90, headers={"Accept": "application/json", "User-Agent": "market-ops research"})
        r.raise_for_status()
        return [] if r.status_code == 204 else r.json()

    return post


def finra_code(symbol: str) -> str:
    return symbol.replace("-", "")  # BRK-B -> BRKB


def known_date(settlement: str) -> pd.Timestamp:
    return pd.Timestamp(settlement) + pd.offsets.BusinessDay(PUBLICATION_LAG_BDAYS)


def sync(store: Store, symbols: list[str], post: Post, since: str = "2017-12-01", batch: int = 50) -> dict:
    """Fetch all rows for US symbols and upsert them. Returns counts and the symbols FINRA has nothing for."""
    by_code = {finra_code(s): s for s in symbols if "." not in s}
    codes, seen, total = sorted(by_code), set(), 0
    for i in range(0, len(codes), batch):
        offset = 0
        while True:
            page = post(URL, {"limit": PAGE, "offset": offset,
                              "domainFilters": [{"fieldName": "symbolCode", "values": codes[i:i + batch]}],
                              "dateRangeFilters": [{"fieldName": "settlementDate", "startDate": since, "endDate": "2100-01-01"}]})
            rows = [(by_code[r["symbolCode"]], r["settlementDate"], r.get("currentShortPositionQuantity"),
                     r.get("previousShortPositionQuantity"), r.get("averageDailyVolumeQuantity"), r.get("daysToCoverQuantity"),
                     r.get("changePercent"), int(bool(r.get("stockSplitFlag")))) for r in page if r.get("symbolCode") in by_code]
            total += store.add_short_interest(rows)
            seen |= {r[0] for r in rows}
            if len(page) < PAGE:
                break
            offset += PAGE
    return {"symbols": len(seen), "rows": total, "missing": sorted(set(by_code.values()) - seen)}

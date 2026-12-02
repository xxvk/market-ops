"""Exchange announcements for China A-shares (cninfo) and Hong Kong (HKEXnews). Free, no key, full history, undocumented web
endpoints (verified by direct request on 2026-12-01; re-check if they break). Each document gets known_at = the exchange's own
publication timestamp, so historical backfills are usable in event studies right away. The ticker is known from the query
(no text matching). Etiquette: one request per 1.5 s, browser-like User-Agent, small date windows."""
from __future__ import annotations

import hashlib
import json
import re
import time
from datetime import date, datetime, timedelta, timezone
from typing import Callable

from storage.base import Store

UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/124 Safari/537.36 market-ops-research"
CNINFO = "https://www.cninfo.com.cn"
HKEX = "https://www1.hkexnews.hk"
HKT = timezone(timedelta(hours=8))


class Http:
    def __init__(self, min_interval: float = 1.5):
        import requests

        self.s, self.gap, self.last = requests.Session(), min_interval, 0.0
        self.s.headers["User-Agent"] = UA

    def _wait(self) -> None:
        time.sleep(max(0.0, self.last + self.gap - time.time()))
        self.last = time.time()

    def post_json(self, url: str, data: dict) -> dict:
        self._wait()
        r = self.s.post(url, data=data, timeout=60, headers={"Referer": f"{CNINFO}/new/disclosure"})
        r.raise_for_status()
        return r.json()

    def get_text(self, url: str, params: dict | None = None) -> str:
        self._wait()
        r = self.s.get(url, params=params, timeout=60)
        r.raise_for_status()
        return r.text


def _utc(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _doc(source: str, key: str, symbol: str, title: str, url: str, published: str, now: str, snippet: str = "") -> dict:
    return {"sha256": hashlib.sha256(f"{source}|{key}".encode()).hexdigest(), "source": source, "kind": "archive",
            "url": url, "title": title[:300], "snippet": snippet[:300], "published_at": published, "fetched_at": now,
            "known_at": published, "tickers": symbol}


CN_TYPES = [  # first match wins; plain title keywords so every label is auditable
    ("earnings", ("年度报告", "半年度报告", "季度报告", "业绩预告", "业绩快报", "业绩说明会")),
    ("shareholder_change", ("减持", "增持", "权益变动", "持股变动")),
    ("buyback", ("回购",)),
    ("m_and_a", ("重大资产", "收购", "并购", "重组", "资产出售", "要约")),
    ("financing", ("募集资金", "可转换公司债券", "定向增发", "向特定对象发行", "配股", "发行股份")),
    ("incentive", ("股权激励", "限制性股票", "员工持股", "股票期权")),
    ("inquiry_or_risk", ("问询函", "监管函", "立案", "警示函", "风险提示", "退市", "诉讼", "仲裁")),
    ("meeting", ("股东大会", "董事会", "监事会", "决议")),
]


def cn_type(title: str) -> str:
    return next((label for label, kws in CN_TYPES if any(k in title for k in kws)), "other")


# ---- China: cninfo -------------------------------------------------------------------------------------------------

def cn_code(symbol: str) -> str:
    return symbol.split(".")[0]


def cn_org_id(http, code: str) -> str | None:
    """cninfo needs "code,orgId" to filter one stock; orgId comes from its search box endpoint."""
    rows = http.post_json(f"{CNINFO}/new/information/topSearch/query", {"keyWord": code, "maxNum": 5})
    return next((r["orgId"] for r in rows if r.get("code") == code), None)


def cn_fetch(http, symbol: str, org_id: str, start: str, end: str) -> list[dict]:
    """All announcements of one stock between two dates (YYYY-MM-DD), newest first."""
    code, out, page = cn_code(symbol), [], 1
    while True:
        r = http.post_json(f"{CNINFO}/new/hisAnnouncement/query", {
            "pageNum": page, "pageSize": 30, "column": "szse", "tabName": "fulltext", "plate": "", "searchkey": "",
            "secid": "", "category": "", "trade": "", "sortName": "", "sortType": "", "isHLtitle": "true",
            "stock": f"{code},{org_id}", "seDate": f"{start}~{end}"})
        rows = r.get("announcements") or []
        out += rows
        if not rows or len(out) >= int(r.get("totalRecordNum") or 0):
            return out
        page += 1


def cn_known_at(ms: int) -> tuple[str, str]:
    """(published_at, known_at). Many cninfo items carry only a date, stamped exactly 00:00 Beijing time. Using that as the
    moment the market could know would be lookahead (the filing may come out after the close), so a date-only stamp
    becomes known at 23:59 Beijing of that day, i.e. usable from the next session."""
    dt = datetime.fromtimestamp(ms / 1000, timezone.utc)
    local = dt.astimezone(HKT)  # Beijing and Hong Kong are both UTC+8
    known = local.replace(hour=23, minute=59, second=0) if (local.hour, local.minute, local.second) == (0, 0, 0) else local
    return _utc(dt), _utc(known)


def cn_docs(symbol: str, rows: list[dict], now: str) -> list[dict]:
    docs = []
    for a in rows:
        pub, known = cn_known_at(a["announcementTime"])
        title = re.sub(r"</?em>", "", a.get("announcementTitle") or "")
        d = _doc("filing:cninfo", a["announcementId"], symbol, title, f"https://static.cninfo.com.cn/{a['adjunctUrl']}", pub, now,
                 cn_type(title))
        docs.append({**d, "known_at": known})
    return docs


# ---- Hong Kong: HKEXnews -------------------------------------------------------------------------------------------

def hk_stock_id(http, symbol: str) -> int | None:
    code = symbol.split(".")[0].zfill(5)
    txt = http.get_text(f"{HKEX}/search/prefix.do", {"callback": "cb", "lang": "EN", "type": "A", "name": code, "market": "SEHK"})
    m = re.search(r"\((\{.*\})\)", txt, re.S)
    info = json.loads(m.group(1)).get("stockInfo", []) if m else []
    return next((int(i["stockId"]) for i in info if i.get("code") == code), None)


def hk_fetch(http, stock_id: int, start: date, end: date, row_range: int = 100) -> list[dict]:
    """Announcements in [start, end]. If the server says more rows exist than one page, split the window and retry."""
    txt = http.get_text(f"{HKEX}/search/titleSearchServlet.do", {
        "sortDir": 0, "sortByOptions": "DateTime", "category": 0, "market": "SEHK", "stockId": stock_id, "documentType": -1,
        "fromDate": start.strftime("%Y%m%d"), "toDate": end.strftime("%Y%m%d"), "title": "", "searchType": 0,
        "t1code": -2, "t2Gcode": -2, "t2code": -2, "rowRange": row_range, "lang": "EN"})
    d = json.loads(txt)
    rows = json.loads(d.get("result") or "[]")
    if d.get("hasNextRow") and end > start:
        mid = start + (end - start) // 2
        return hk_fetch(http, stock_id, start, mid, row_range) + hk_fetch(http, stock_id, mid + timedelta(days=1), end, row_range)
    return rows


def hk_type(long_text: str) -> str:
    """HKEX's own category, e.g. 'Announcements and Notices - [Quarterly Results]' -> 'quarterly_results'."""
    m = re.search(r"\[(.+?)\]", long_text)
    raw = (m.group(1) if m else long_text.split("<br/>")[0].split(" - ")[0]).strip().lower()
    return re.sub(r"[^a-z0-9]+", "_", raw).strip("_") or "other"


def hk_docs(symbol: str, rows: list[dict], now: str) -> list[dict]:
    docs = []
    for r in rows:
        ts = _utc(datetime.strptime(r["DATE_TIME"], "%d/%m/%Y %H:%M").replace(tzinfo=HKT))
        docs.append(_doc("filing:hkexnews", r["NEWS_ID"], symbol, r["TITLE"], HKEX + r["FILE_LINK"], ts, now,
                         hk_type(r.get("LONG_TEXT") or "")))
    return docs


def sync_symbol(store: Store, http, symbol: str, market: str, start: date, end: date, now: datetime | None = None) -> dict:
    now_s = _utc(now or datetime.now(timezone.utc))
    if market == "CN":
        org = cn_org_id(http, cn_code(symbol))
        if not org:
            return {"symbol": symbol, "found": 0, "added": 0, "note": "orgId not found"}
        docs = cn_docs(symbol, cn_fetch(http, symbol, org, start.isoformat(), end.isoformat()), now_s)
    elif market == "HK":
        sid = hk_stock_id(http, symbol)
        if not sid:
            return {"symbol": symbol, "found": 0, "added": 0, "note": "stockId not found"}
        docs = hk_docs(symbol, hk_fetch(http, sid, start, end), now_s)
    else:
        raise ValueError(f"no announcement source for market {market}")
    return {"symbol": symbol, "found": len(docs), "added": store.add_documents(docs), "note": ""}

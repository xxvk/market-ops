import json
from datetime import date, datetime, timezone

from ingestion.asia_filings import cn_docs, cn_fetch, hk_docs, hk_fetch, hk_stock_id, sync_symbol
from ingestion.edinet import sec_code, sync_days, to_docs
from storage import SqliteStore

NOW = datetime(2026, 12, 1, 9, 0, tzinfo=timezone.utc)
CN = {"announcementId": "111", "announcementTitle": "<em>董事会</em>决议公告", "announcementTime": 1795788470000,
      "adjunctUrl": "finalpage/2026-11-27/111.PDF"}
HK = {"NEWS_ID": "9", "TITLE": "RESULTS", "DATE_TIME": "18/11/2026 16:30", "FILE_LINK": "/listedco/a.pdf",
      "LONG_TEXT": "Quarterly Results<br/>x"}


class Fake:
    def __init__(self, pages=None, hk=None):
        self.pages, self.hk, self.calls = pages or [], hk or [], []

    def post_json(self, url, data):
        self.calls.append((url, data))
        if "topSearch" in url:
            return [{"code": "600519", "orgId": "gssh0600519"}]
        p = self.pages[min(data["pageNum"], len(self.pages)) - 1]
        return {"announcements": p, "totalRecordNum": sum(len(x) for x in self.pages)}

    def get_text(self, url, params=None):
        self.calls.append((url, params))
        if "prefix" in url:
            return 'cb({"more":"1","stockInfo":[{"stockId":7609,"code":"00700","name":"TENCENT"}]});'
        key = (params["fromDate"], params["toDate"])
        return json.dumps(self.hk(key))


def test_cn_docs_timestamp_title_and_pagination():
    h = Fake(pages=[[CN], [{**CN, "announcementId": "112"}]])
    rows = cn_fetch(h, "600519.SS", "gssh0600519", "2026-11-27", "2026-11-27")
    assert len(rows) == 2 and h.calls[-1][1]["stock"] == "600519,gssh0600519" and h.calls[-1][1]["pageNum"] == 2
    d = cn_docs("600519.SS", rows[:1], "t")[0]
    assert d["known_at"] == "2026-11-27T14:07:50Z" and d["title"] == "董事会决议公告" and d["tickers"] == "600519.SS"
    assert d["url"] == "https://static.cninfo.com.cn/finalpage/2026-11-27/111.PDF" and d["kind"] == "archive"


def test_hk_time_conversion_and_stock_id():
    d = hk_docs("0700.HK", [HK], "t")[0]
    assert d["known_at"] == "2026-11-18T08:30:00Z" and d["snippet"] == "quarterly_results" and d["url"].endswith("/listedco/a.pdf")
    assert hk_stock_id(Fake(), "0700.HK") == 7609


def test_hk_splits_window_when_more_rows():
    def resp(key):
        wide = key == ("20261101", "20261130")
        return {"result": json.dumps([HK] if not wide else []), "hasNextRow": wide}
    rows = hk_fetch(Fake(hk=resp), 7609, date(2026, 11, 1), date(2026, 11, 30))
    assert len(rows) == 2  # two half-windows, one row each


def test_sync_symbol_dedupes_on_rerun(tmp_path):
    store = SqliteStore(tmp_path / "t.db", use_vec=False)
    h = Fake(pages=[[CN]])
    a = sync_symbol(store, h, "600519.SS", "CN", date(2026, 11, 27), date(2026, 11, 27), NOW)
    b = sync_symbol(store, h, "600519.SS", "CN", date(2026, 11, 27), date(2026, 11, 27), NOW)
    assert (a["added"], b["added"]) == (1, 0)
    assert len(store.documents(kinds=("archive",), source="filing:cninfo")) == 1


def test_edinet_matching_and_jst_conversion(tmp_path):
    assert sec_code("8035.T") == "80350" and sec_code("285A.T") == "285A0"
    rows = [{"docID": "S100A", "secCode": "80350", "filerName": "Tokyo Electron", "docTypeCode": "120",
             "submitDateTime": "2026-11-27 15:00"}, {"docID": "S100B", "secCode": None, "submitDateTime": "2026-11-27 15:00"},
            {"docID": "S100C", "secCode": "99990", "submitDateTime": "2026-11-27 15:00"}]
    docs = to_docs(rows, {"80350": "8035.T"}, "t")
    assert len(docs) == 1 and docs[0]["known_at"] == "2026-11-27T06:00:00Z" and docs[0]["tickers"] == "8035.T"
    store = SqliteStore(tmp_path / "t.db", use_vec=False)
    calls = []
    r = sync_days(store, lambda u, p: (calls.append(p), {"results": rows})[1], "K", ["8035.T"], date(2026, 11, 26), date(2026, 11, 27), NOW)
    assert r["days"] == 2 and calls[0]["Subscription-Key"] == "K" and r["added"] == 1  # same docID both days -> deduped


def test_cn_date_only_stamp_is_not_known_before_end_of_day():
    midnight = int(datetime(2026, 11, 26, 16, 0, tzinfo=timezone.utc).timestamp() * 1000)  # 00:00 on 27 Nov, Beijing
    d = cn_docs("600519.SS", [{**CN, "announcementTime": midnight}], "t")[0]
    assert d["published_at"] == "2026-11-26T16:00:00Z" and d["known_at"] == "2026-11-27T15:59:00Z"
    real = cn_docs("600519.SS", [CN], "t")[0]  # a genuine intraday stamp is kept as is
    assert real["known_at"] == real["published_at"] == "2026-11-27T14:07:50Z"


def test_edinet_key_prefers_env(monkeypatch):
    from ingestion.edinet import load_key
    monkeypatch.setenv("MARKET_OPS_EDINET_KEY", "abc")
    assert load_key() == "abc"


def test_types_are_rule_based_and_stored_in_snippet():
    from ingestion.asia_filings import cn_type, hk_type
    assert cn_type("关于控股股东减持股份的公告") == "shareholder_change" and cn_type("2026年第三季度报告") == "earnings"
    assert cn_type("关于召开投资者交流会的公告") == "other"
    assert hk_type("Announcements and Notices - [Quarterly Results]<br/>") == "quarterly_results"
    assert hk_docs("0700.HK", [HK], "t")[0]["snippet"] == "quarterly_results"
    assert cn_docs("600519.SS", [CN], "t")[0]["snippet"] == "meeting"
    assert to_docs([{"docID": "x", "secCode": "80350", "docTypeCode": "120", "submitDateTime": "2026-11-27 15:00"}],
                   {"80350": "8035.T"}, "t")[0]["snippet"] == "securities_report"

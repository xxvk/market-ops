import json

import numpy as np
import pandas as pd
import pytest

from ingestion.federal_register import fetch_documents, sync_archive
from ingestion.ticker_rules import build_rules
from ingestion.wikipedia import BASE, series_name, sync_title, views
from storage import SqliteStore
from validation.align import to_next_session
from validation.wiki_pipeline import attention_signal, run_wiki_validation
from weighting.watchlist import Entry


def _fr_getter(pages):
    calls = []

    def get(url, params):
        calls.append((url, params))
        return pages[len(calls) - 1]
    return get, calls


def test_federal_register_follows_pagination_and_sets_known_at_to_publication_morning():
    pages = [{"results": [{"title": "Entity List additions: Foo Semiconductor", "document_number": "2026-1", "publication_date": "2026-03-02",
                           "html_url": "https://fr/1", "type": "Rule", "abstract": "<p>BIS adds Foo.</p>"}], "next_page_url": "https://fr/next"},
             {"results": [{"title": "Other rule", "document_number": "2026-2", "publication_date": "2026-03-09", "html_url": "https://fr/2",
                           "type": "Rule", "abstract": None}], "next_page_url": None}]
    get, calls = _fr_getter(pages)
    store = SqliteStore(":memory:", use_vec=False)
    rules = build_rules([Entry("NVDA", "US", "n", ("ai",), gdelt_query="NVIDIA")])
    r = sync_archive(store, {"name": "bis", "agency": "industry-and-security-bureau", "tickers": ["NVDA"]}, get, rules)
    assert r["documents"] == 2 and r["added"] == 2 and calls[1] == ("https://fr/next", None)  # second call carries no params
    d = store.documents(kinds=("archive",))
    assert d[0]["known_at"] == "2026-03-02T11:00:00Z" and d[0]["tickers"] == "NVDA" and d[0]["source"] == "archive:bis"
    assert sync_archive(store, {"name": "bis", "agency": "x"}, _fr_getter(pages)[0], rules)["added"] == 0  # idempotent
    assert calls[0][1]["conditions[type][]"] == ["RULE"] and calls[0][1]["per_page"] == 1000


def _wiki_get(log, start_total=10):
    def get(url, params):
        log.append(url)
        a, b = url.rstrip("/").split("/")[-2:]
        days = pd.date_range(a, b)
        return {"items": [{"timestamp": d.strftime("%Y%m%d00"), "views": 100 + i} for i, d in enumerate(days)]}
    return get


def test_wikipedia_sync_is_incremental_and_uses_complete_days_only():
    s, log = SqliteStore(":memory:", use_vec=False), []
    today = pd.Timestamp("2026-11-10").date()
    assert sync_title(s, "Tesla, Inc.", _wiki_get(log), start="2026-11-01", today=today) == 9  # 1..9 Nov: today is incomplete
    assert "Tesla%2C_Inc./daily/20261101/20261109" in log[0]
    assert sync_title(s, "Tesla, Inc.", _wiki_get(log), start="2026-11-01", today=pd.Timestamp("2026-11-12").date()) == 2
    assert log[1].endswith("20261110/20261111") and len(views(s, "Tesla, Inc.")) == 11
    assert sync_title(s, "Tesla, Inc.", _wiki_get(log), start="2026-11-01", today=pd.Timestamp("2026-11-12").date()) == 0


def test_to_next_session_never_uses_a_value_on_its_own_date():
    idx = pd.bdate_range("2026-11-02", periods=8)  # Mon..Wed(next week)
    s = pd.Series([1.0, 2.0], index=[idx[0], idx[4]])  # Monday and Friday observations
    out = to_next_session(s, idx)
    assert list(out.index) == [idx[1], idx[5]]  # Fri value lands on the next Monday, not on Friday
    assert out.iloc[0] == 1.0 and out.iloc[1] == 2.0
    assert to_next_session(pd.Series([5.0], index=[idx[-1]]), idx).empty  # nothing after the last session


def test_attention_signal_is_causal_and_lagged():
    idx = pd.bdate_range("2022-01-03", periods=300)
    v = pd.Series(np.random.default_rng(0).integers(100, 200, 300).astype(float), index=idx)
    full = attention_signal(v, idx)
    part = attention_signal(v.iloc[:200], idx[:200])
    pd.testing.assert_series_equal(full.reindex(idx[:200]), part.reindex(idx[:200]), check_names=False)
    # a spike on day d shows up no earlier than the next session
    spike = v.copy()
    spike.iloc[150] = 1e6
    changed = (attention_signal(spike, idx) - full).abs().fillna(0) > 1e-9
    assert changed.index[changed].min() == idx[151]


def test_wiki_validation_targets_absolute_returns_and_flags_non_directional():
    n = 1100
    idx = pd.bdate_range("2019-01-02", periods=n)
    rng = np.random.default_rng(3)
    att = rng.normal(0, 1, n)
    lv = 6 + 0.3 * att
    ret = rng.normal(0, 0.01, n)
    ret[2:] *= 1 + 0.8 * np.clip(att[:-2], 0, None)  # a surge on day t makes the move on day t+2 larger
    close = 100 * np.cumprod(1 + ret)
    px = pd.DataFrame({"Open": close, "High": close, "Low": close, "Close": close, "Volume": 1}, index=idx)
    s = SqliteStore(":memory:", use_vec=False)
    s.add_macro(series_name("Fake Co"), [(d.date().isoformat(), float(np.expm1(v))) for d, v in zip(idx, lv)])
    rows = run_wiki_validation(s, [Entry("FAKE", "US", "f", ("x",), wiki="Fake Co")], "2019-01-01", "2024-01-01", lambda a, b, c: px)
    assert rows[0]["directional"] is False and rows[0]["signal"] == "wiki_attention" and rows[0]["oos_ic"] > 0

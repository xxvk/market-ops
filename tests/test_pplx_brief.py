import json
from datetime import datetime, timedelta, timezone

from ingestion.pplx_brief import batches, build_prompt, fresh_symbols, parse_items, store_items
from storage import SqliteStore
from weighting.watchlist import Entry

NOW = datetime(2026, 12, 1, 9, 0, tzinfo=timezone.utc)
E = [Entry(s, m, n, ("x",)) for s, m, n in [("NVDA", "US", "NVIDIA"), ("MU", "US", "Micron"), ("AAPL", "US", "Apple"),
                                            ("8035.T", "JP", "Tokyo Electron"), ("6857.T", "JP", "Advantest")]]
ANS = """```json
[{"symbol":"nvda","materiality":3,"direction":1,"event_type":"earnings","summary":"Beat.[1]","sources":["https://a.com"]},
 {"symbol":"MU","materiality":9,"direction":-5,"event_type":"weird","summary":"x"},
 {"symbol":"ZZZ","materiality":1,"direction":1},
 {"symbol":"NVDA","materiality":0,"direction":0}]
```"""


def test_batches_group_by_market_then_chunk():
    g = batches(E, 2)
    assert [[e.symbol for e in x] for x in g] == [["NVDA", "MU"], ["AAPL"], ["8035.T", "6857.T"]]


def test_parse_clamps_filters_and_reports_missing():
    items, missing = parse_items(ANS, ["NVDA", "MU", "AAPL"])
    by = {i["symbol"]: i for i in items}
    assert set(by) == {"NVDA", "MU"} and missing == ["AAPL"]  # unrequested ZZZ dropped, duplicate NVDA ignored
    assert by["NVDA"]["summary"] == "Beat." and by["NVDA"]["direction"] == 1
    assert by["MU"]["materiality"] == 3 and by["MU"]["direction"] == -1 and by["MU"]["event_type"] == "other"
    assert parse_items("sorry, no json", ["NVDA"]) == ([], ["NVDA"])


def test_direction_forced_zero_when_not_material():
    items, _ = parse_items('[{"symbol":"MU","materiality":0,"direction":1}]', ["MU"])
    assert items[0]["direction"] == 0


def test_store_hidden_from_default_and_fresh_skip(tmp_path):
    store = SqliteStore(tmp_path / "t.db", use_vec=False)
    items, _ = parse_items(ANS, ["NVDA", "MU"])
    ts = NOW.strftime("%Y-%m-%dT%H:%M:%SZ")
    assert store_items(store, items, ts, None) == 2 and store.documents() == []
    assert json.loads(store.documents(kinds=("research",))[0]["title"] and "{}") == {}
    assert fresh_symbols(store, NOW + timedelta(hours=3), 12) == {"NVDA", "MU"}
    assert fresh_symbols(store, NOW + timedelta(hours=13), 12) == set()


def test_prompt_lists_every_ticker_and_keeps_json_braces():
    t = 'schema {{"symbol": "x"}} {events} {market}\n{tickers}'
    p = build_prompt(t, E[:2])
    assert '{"symbol": "x"}' in p and "- NVDA: NVIDIA" in p and "- MU: Micron" in p and "US" in p

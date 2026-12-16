import json

import pandas as pd
import pytest

from portfolio.holdings import Position
from research import universe
from research.export import panel
from storage import SqliteStore
from weighting.watchlist import Entry, Watchlist

WL = Watchlist({}, [Entry("AAA", "US", "a", ("x",)), Entry("BBB", "US", "b", ("x",))])


def _pages(n_sp=500, n_ndx=100):
    rows = "".join(f"<tr><td>{'BRK.B' if i == 0 else f'S{i}'}</td><td>n</td><td>2020-06-{1 + i % 28:02d}</td></tr>" for i in range(n_sp))
    html = f'<table id="constituents"><tr><th>Symbol</th><th>Security</th><th>Date added</th></tr>{rows}</table>'
    ndx = json.dumps({"data": {"data": {"rows": [{"symbol": f"S{i}"} for i in range(1, n_ndx)] + [{"symbol": "ONLYNDX"}]}}})
    return lambda url: html if url == universe.SP500_URL else ndx


def test_members_merge_both_indexes_and_refuse_a_broken_page():
    m = universe.members(_pages())
    assert m["BRK-B"] == {"indexes": ["sp500"], "added": "2020-06-01"} and m["S1"]["indexes"] == ["sp500", "ndx"]
    assert m["ONLYNDX"] == {"indexes": ["ndx"], "added": None}
    with pytest.raises(ValueError, match="broken"):
        universe.members(_pages(n_sp=20))


def test_core_is_holdings_when_there_are_any_else_the_watchlist():
    assert universe.core_symbols(WL, positions=[Position("ZZZ", 1), Position("7203.T", 1)]) == (["ZZZ"], "holdings")
    names, source = universe.core_symbols(WL, positions=[])
    assert names == ["AAA", "BBB"] and "empty" in source


def test_index_members_count_from_their_date_added_but_core_names_keep_history():
    wide, own = SqliteStore(":memory:", use_vec=False), SqliteStore(":memory:", use_vec=False)
    days = pd.bdate_range("2019-01-01", "2021-12-31")

    def download(symbols, start, end):
        return {s: pd.DataFrame({"Open": 1.0, "High": 1.0, "Low": 1.0, "Close": 1.0, "Volume": 1.0}, index=days)
                for s in symbols if s != "GONE"}

    assert universe.update_prices(wide, ["NEW", "AAA", "GONE"], "2022-01-01", download=download) == ["GONE"]
    members = {"NEW": {"added": "2021-01-04"}, "AAA": {"added": "2021-01-04"}}
    data, mapping = panel(own, WL, universe=members, wide=wide, core=["AAA"])
    first = {mapping[c]: g.index.get_level_values("datetime").min() for c, g in data.groupby(level="instrument")}
    assert first["NEW"] == pd.Timestamp("2021-01-04") and first["AAA"] == pd.Timestamp("2019-01-01")

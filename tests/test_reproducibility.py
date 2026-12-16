import json

import pandas as pd
import pytest

from cli.replay_cmds import replay
from cli.validate_all import validate_all
from research.ledger import HOLDOUT_START, Ledger, proposer_view
from storage import SqliteStore
from tests.test_validate_all import _fred_csv, _loader
from validation import manifest
from weighting.model import CONFIG_DIR
from weighting.watchlist import load_watchlist


def test_same_inputs_replay_to_the_same_numbers_and_a_change_is_named(tmp_path):
    wl = load_watchlist(CONFIG_DIR / "watchlist.yaml")
    store = SqliteStore(":memory:", use_vec=False)
    kw = dict(store=store, fred_get=_fred_csv, wl=wl, weights_path=tmp_path / "w.yaml")
    validate_all("2018-01-01", "2026-12-01", False, tmp_path / "a", loader=_loader("NVDA"), **kw)
    path = tmp_path / "a" / "manifest_2018-01-01_2026-12-01.json"
    assert replay(path, store=store, loader=_loader("NVDA"), wl=wl) == []
    diffs = replay(path, store=store, loader=_loader("MU"), wl=wl)  # different price data -> different numbers
    assert any(d.startswith("result:") for d in diffs)
    store.add_macro("wiki:other", [("2020-01-02", 1.0)])
    assert any(d.startswith("data.macro_series") for d in replay(path, store=store, loader=_loader("NVDA"), wl=wl))
    assert json.loads(path.read_text())["n_tests"] > 0


def test_later_appends_do_not_change_the_hash_of_the_covered_window():
    s = SqliteStore(":memory:", use_vec=False)
    s.add_macro("X", [("2026-01-05", 1.0)])
    before = manifest.data_hashes(s, "2026-02-01")
    s.add_macro("X", [("2026-03-01", 2.0)])
    assert manifest.data_hashes(s, "2026-02-01") == before
    s.add_macro("X", [("2026-01-05", 9.0)])  # history rewritten
    assert manifest.data_hashes(s, "2026-02-01") != before


def test_ledger_requires_registration_refuses_sign_flips_and_counts_everything(tmp_path):
    led = Ledger(tmp_path / "l.jsonl")
    a = led.register("rank(volume) - rank(close)", 1, "next_day_return", "US", "human")
    assert led.register("rank(volume)-rank(close)", 1, "next_day_return", "US", "agent") == a
    with pytest.raises(ValueError, match="opposite sign"):
        led.register("rank(volume) - rank(close)", -1, "next_day_return", "US", "agent")
    with pytest.raises(ValueError, match="fixed"):
        led.register("x", 0, "next_day_return", "US", "agent")
    with pytest.raises(KeyError, match="never registered"):
        led.record_result("deadbeef", {"oos_ic": 1})
    led.register("delta(close, 5)", -1, "next_day_return", "US", "agent")
    led.record_result(a, {"oos_ic": 0.01})
    assert led.family_size() == 2 and len(led.records()) == 3


def test_proposers_never_see_the_holdout():
    idx = pd.bdate_range("2026-12-01", periods=20)
    s = pd.Series(range(20), index=idx)
    assert proposer_view(s).index.max() < pd.Timestamp(HOLDOUT_START)
    multi = pd.DataFrame({"v": range(40)}, index=pd.MultiIndex.from_product([idx, ["a", "b"]]))
    assert proposer_view(multi).index.get_level_values(0).max() < pd.Timestamp(HOLDOUT_START)

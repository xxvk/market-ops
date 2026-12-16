import numpy as np
import pandas as pd

from ingestion import finra
from storage import SqliteStore
from validation.short_interest import panel, run


def _row(code, day, shares, previous, dtc=2.0, split=None):
    return {"symbolCode": code, "settlementDate": day, "currentShortPositionQuantity": shares, "previousShortPositionQuantity": previous,
            "averageDailyVolumeQuantity": 1000, "daysToCoverQuantity": dtc, "changePercent": None, "stockSplitFlag": split}


def test_sync_pages_maps_class_shares_and_reports_missing():
    calls = []

    def post(url, body):
        calls.append(body)
        if body["offset"] == 0:
            return [_row("BRKB", f"2020-01-{d:02d}", 1, 1) for d in (15, 31)] + [_row("ZZZZ", "2020-01-15", 1, 1)]
        return []

    s = SqliteStore(":memory:", use_vec=False)
    r = finra.sync(s, ["BRK-B", "GONE", "7203.T"], post)
    assert r == {"symbols": 1, "rows": 2, "missing": ["GONE"]} and s.short_interest(["BRK-B"])[0][0] == "BRK-B"
    assert calls[0]["domainFilters"][0]["values"] == ["BRKB", "GONE"]  # non-US symbols are never asked for


def test_figures_are_usable_only_well_after_settlement():
    assert finra.known_date("2026-11-30") == pd.Timestamp("2026-12-14")  # FINRA published this one on Dec 9
    assert finra.known_date("2026-06-15") > pd.Timestamp("2026-06-25")


def _world(effect, seed=0, names=40, periods=60):
    rng = np.random.default_rng(seed)
    settle = [d.date().isoformat() for d in pd.date_range("2020-01-15", periods=periods, freq="14D")]
    known = [finra.known_date(s) for s in settle]
    days = pd.bdate_range("2020-01-01", known[-1] + pd.Timedelta(days=30))
    symbols = [f"N{i:02d}" for i in range(names)]
    change = rng.normal(0, 0.1, (periods, names))
    closes = np.full((len(days), names), 100.0)
    daily = rng.normal(0, 0.005, closes.shape)
    for p, start in enumerate(known[:-1]):
        a, b = days.searchsorted(start), days.searchsorted(known[p + 1])
        daily[a + 1:b + 1] -= effect * change[p] / (b - a)  # rising shorts -> lower returns until the next figure
    closes = 100 * np.cumprod(1 + daily, axis=0)
    store = SqliteStore(":memory:", use_vec=False)
    store.add_short_interest([(s, settle[p], 1000 * (1 + change[p, i]), 1000, 100, 1 + change[p, i], 0, 0)
                              for p in range(periods) for i, s in enumerate(symbols)])
    return store, symbols, pd.DataFrame(closes, index=days, columns=symbols)


def test_planted_effect_is_found_and_noise_is_not():
    for effect, found in ((0.2, True), (0.0, False)):
        store, symbols, closes = _world(effect, seed=1)
        res = {r["signal"]: r for r in run(store, {"U": symbols}, closes)}
        assert res["si_change"]["folds"] >= 5 and (res["si_change"]["suggested_prior"] > 0) == found
        assert res["si_change"]["directional"] is False


def test_split_rows_are_dropped():
    s = SqliteStore(":memory:", use_vec=False)
    s.add_short_interest([("A", "2020-01-15", 100, 100, 1, 1, 0, 0), ("A", "2020-01-31", 300, 100, 1, 1, 200, 1)])
    assert list(panel(s, ["A"])["settlement"]) == ["2020-01-15"]

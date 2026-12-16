import json

import numpy as np
import pandas as pd

from ingestion.polymarket import HISTORY_URL, SEARCH_URL, price_history, search_markets
from validation.polymarket_pipeline import probability_signal, run_polymarket_validation


def _world(informative, seed=0, n=1000, n_markets=4):
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2021-01-04", periods=n)
    shock = rng.normal(0, 0.004, n)  # small enough that the walk rarely hits the [0.01, 0.99] clip
    ret = rng.normal(0, 0.01, n)
    if informative:
        ret[1:] += 1.2 * shock[:-1]
    close = 100 * np.cumprod(1 + ret)
    px = pd.DataFrame({"Open": close, "High": close, "Low": close, "Close": close, "Volume": 1}, index=idx)
    markets, hist = [], {}
    for i in range(n_markets):
        p = np.clip(0.5 + np.cumsum(shock + rng.normal(0, 0.001, n)), 0.01, 0.99)
        tok = f"tok{i}"
        hist[tok] = {"data": [{"timestamp": int(d.timestamp()), "price": float(v), "resolution_seconds": 86400} for d, v in zip(idx, p)]}
        markets.append({"question": f"Q{i}", "clobTokenIds": json.dumps([tok, "no"]), "startDate": "2021-01-01T00:00:00Z",
                        "endDate": "2025-01-01T00:00:00Z", "volume": "500000", "closed": True})
    search = {"events": [{"markets": markets}], "pagination": {"hasMore": False}}

    def get(url, params):
        return search if url == SEARCH_URL else hist[params["token_id"]]

    return px, get


def test_search_and_history_parse(tmp_path):
    _, get = _world(True)
    mk = search_markets("anything", get, cache_dir=tmp_path)
    assert len(mk) == 4 and mk["token"].iloc[0] == "tok0"
    s = price_history("tok0", get, tmp_path)
    assert len(s) == 1000 and s.between(0, 1).all()


def test_probability_signal_ignores_thin_markets():
    s = pd.Series([0.5, 0.6, 0.7, 0.8, 0.9, 1.0], index=pd.bdate_range("2024-01-01", periods=6))
    assert probability_signal({"a": s}, {"a": 100.0}, min_volume=10_000).empty


def test_pipeline_informative_vs_noise(tmp_path):
    cfg = tmp_path / "pm.yaml"
    cfg.write_text("signals:\n  s:\n    query: x\n    target: FAKE\n    direction: 1\n")
    for informative, expect in ((True, True), (False, False)):
        d = tmp_path / str(informative)
        d.mkdir()
        px, get = _world(informative, seed=7)
        res = run_polymarket_validation(get, "2021-01-01", "2025-12-31", loader=lambda s, a, b: px,
                                        config_path=cfg, cache_dir=d)
        assert (res[0]["suggested_prior"] > 0) == expect


def test_data_api_shape_paginates_and_drops_the_live_snapshot(tmp_path):
    day = 86400
    pages = [{"data": [{"timestamp": 20000 * day, "price": 0.2, "resolution_seconds": day}], "pagination": {"has_more": True, "next_cursor": "c"}},
             {"data": [{"timestamp": 20001 * day, "price": 0.3, "resolution_seconds": day},
                       {"timestamp": 20001 * day + 50000, "price": 0.9, "resolution_seconds": 0}],  # "now", mid-day
              "pagination": {"has_more": False, "next_cursor": None}}]
    seen = []

    def get(url, params):
        seen.append((url, params))
        return pages[len(seen) - 1]

    s = price_history("tok", get, tmp_path)
    assert list(s.values) == [0.2, 0.3] and seen[1][1]["cursor"] == "c" and seen[0][0] == HISTORY_URL
    assert seen[0][1]["token_id"] == "tok" and "data-api.polymarket.com/v2/prices-history" in HISTORY_URL
    assert list(price_history("tok", lambda *a: 1 / 0, tmp_path).values) == [0.2, 0.3]  # cached

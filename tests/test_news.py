import json

import numpy as np
import pandas as pd

from ingestion.gdelt import daily_news
from validation.news_pipeline import run_news_validation


def _payload(values, idx):
    return json.dumps({"timeline": [{"series": "x", "data": [
        {"date": d.strftime("%Y%m%dT000000Z"), "value": float(v)} for d, v in zip(idx, values)]}]})


def _setup(informative, tmp_path, n=1200, seed=0):
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2018-01-02", periods=n)
    tone = rng.normal(0, 1, n)
    ret = rng.normal(0, 0.01, n)
    if informative:
        ret[1:] += 0.004 * tone[:-1]
    close = 100 * np.cumprod(1 + ret)
    px = pd.DataFrame({"Open": close, "High": close, "Low": close, "Close": close, "Volume": 1}, index=idx)
    vol = np.abs(rng.normal(1, 0.1, n)) + 0.5
    texts = {"timelinetone": _payload(tone, idx), "timelinevol": _payload(vol, idx)}

    def get(params):
        return texts[params["mode"]]

    return px, get


def test_gdelt_parse_and_cache(tmp_path):
    px, get = _setup(True, tmp_path)
    df = daily_news("Fake Corp", "2018-01-01", "2022-12-31", get, cache_dir=tmp_path)
    assert list(df.columns) == ["tone", "volume"] and len(df) == len(px)
    assert len(list(tmp_path.glob("*.json"))) == 2
    assert daily_news("Fake Corp", "2018-01-01", "2022-12-31", lambda p: 1 / 0, cache_dir=tmp_path).equals(df)


def test_informative_news_tone_gets_prior_noise_does_not(tmp_path):
    for informative, expect_positive in ((True, True), (False, False)):
        d = tmp_path / str(informative)
        d.mkdir()
        px, get = _setup(informative, d, seed=5)
        res = run_news_validation({"FAKE": "Fake Corp"}, "2018-01-01", "2022-12-31", get,
                                  loader=lambda s, a, b: px, cache_dir=d)
        tone = next(r for r in res if r["signal"] == "news_tone")
        assert (tone["suggested_prior"] > 0) == expect_positive


def test_news_tone_is_archived_when_a_store_is_given(tmp_path):
    from storage import SqliteStore

    px, get = _setup(True, tmp_path, n=700)
    store = SqliteStore(":memory:", use_vec=False)
    run_news_validation({"FAKE": "Fake Corp"}, "2018-01-01", "2020-12-31", get, loader=lambda s, a, b: px,
                        cache_dir=tmp_path, store=store)
    assert store.stats()["news_daily"] == len(px)


def test_rate_limit_keeps_what_was_fetched_and_stops_asking(tmp_path, capsys):
    from validation.news_pipeline import month_start

    assert month_start("2026-12-14") == "2026-12-01"
    px, get = _setup(True, tmp_path, n=700)
    calls = []

    def limited(params):
        calls.append(params["query"] if "query" in params else 1)
        if len(calls) > 2:  # the first ticker (tone + volume) gets through
            raise RuntimeError("GDELT keeps rate-limiting this IP")
        return get(params)

    names = {"AAA": "a co", "BBB": "b co", "CCC": "c co", "DDD": "d co", "EEE": "e co"}
    res = run_news_validation(names, "2018-01-01", "2020-12-31", limited, loader=lambda s, a, b: px, cache_dir=tmp_path)
    assert {r["ticker"] for r in res} == {"AAA"} and len(calls) == 4  # two failures, then no more requests
    assert "4 of 5 tickers still missing" in capsys.readouterr().out

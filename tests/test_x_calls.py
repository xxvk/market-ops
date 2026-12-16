import math

import pandas as pd
import yaml

from storage import SqliteStore
from validation.x_calls import binom_sf, compile_lexicon, direction, extract_calls, run_x_calls, summarize, wilson
from weighting.model import config_path

LEX = compile_lexicon(yaml.safe_load(config_path("x_direction.yaml").read_text()))


def test_direction_rules_and_ties():
    assert direction("Very bullish on $IREN, buying more", LEX) == 1
    assert direction("$MU looks overvalued, selling", LEX) == -1
    assert direction("bullish but also bearish", LEX) == 0
    assert direction("long-term holder of nothing", LEX) == 0 and direction("short supply of HBM", LEX) == 0
    assert direction("just a chart", LEX) == 0


def test_binomial_and_wilson_are_sane():
    assert math.isclose(binom_sf(8, 10), 56 / 1024)
    assert binom_sf(0, 5) == 1.0
    lo, hi = wilson(8, 10)
    assert 0.5 < lo < 0.8 < hi < 1.0


def test_extract_skips_list_posts_and_unscored_posts():
    docs = [{"source": "x:a", "snippet": "bullish $IREN", "tickers": "IREN", "published_at": "2026-11-02T15:00:00Z"},
            {"source": "x:a", "snippet": "bullish on all", "tickers": "A,B,C,D", "published_at": "2026-11-02T15:00:00Z"},
            {"source": "x:a", "snippet": "a chart", "tickers": "IREN", "published_at": "2026-11-02T15:00:00Z"}]
    calls, skipped = extract_calls(docs, LEX)
    assert [c["ticker"] for c in calls] == ["IREN"] and skipped == {"no_direction": 1, "list_post": 1}


def test_small_samples_are_shrunk_and_untested():
    rows = summarize([{"hit": True, "domain": "d", "month": "2026-11"}] * 3, min_calls=5)
    cell = [r for r in rows if r["level"] == "cell"][0]
    assert cell["raw"] == 1.0 and cell["shrunk"] < 0.7 and cell["p"] != cell["p"]  # NaN: not tested
    assert rows[0]["level"] == "overall"


def test_end_to_end_with_a_planted_edge():
    s = SqliteStore(":memory:", use_vec=False)
    days = pd.bdate_range("2026-10-01", "2026-11-27")
    px = pd.DataFrame({"Close": [100.0 * 1.01 ** i for i in range(len(days))]}, index=days)  # steady rise
    flat = pd.DataFrame({"Close": [100.0] * len(days)}, index=days)
    loader = lambda sym, a, b: flat if sym == "SPY" else px
    for i, d in enumerate(days[2:-2]):
        s.add_documents([{"sha256": str(i), "source": "x:a", "kind": "late", "title": "bullish", "snippet": "bullish $NVDA",
                          "published_at": f"{d.date()}T14:00:00Z", "tickers": "NVDA", "known_at": "2026-12-01T00:00:00Z"}])
    r = run_x_calls(s, loader, LEX, "2026-10-01", "2026-12-01", {}, {"NVDA": "ai_compute"}, min_calls=5)
    assert r["scored"] > 20 and r["rows"][0]["hits"] == r["rows"][0]["n"]
    assert all(x["p"] < 0.05 for x in r["rows"] if x["level"] == "cell" and x["p"] == x["p"])


def test_pure_noise_does_not_validate():
    import numpy as np

    rng = np.random.default_rng(7)
    s = SqliteStore(":memory:", use_vec=False)
    days = pd.bdate_range("2026-01-01", "2026-11-27")
    px = pd.DataFrame({"Close": 100 * np.cumprod(1 + rng.normal(0, 0.02, len(days)))}, index=days)
    flat = pd.DataFrame({"Close": [100.0] * len(days)}, index=days)
    loader = lambda sym, a, b: flat if sym == "SPY" else px
    for i, d in enumerate(days[2:-2]):
        word = "bullish" if rng.random() < 0.5 else "bearish"
        s.add_documents([{"sha256": str(i), "source": "x:a", "kind": "late", "title": word, "snippet": f"{word} $NVDA",
                          "published_at": f"{d.date()}T14:00:00Z", "tickers": "NVDA", "known_at": "2026-12-01T00:00:00Z"}])
    r = run_x_calls(s, loader, LEX, "2026-01-01", "2026-12-01", {}, {"NVDA": "ai_compute"}, min_calls=5)
    assert r["scored"] > 100
    assert all(not (x.get("fdr_q", 1.0) < 0.05) for x in r["rows"])


def test_binomial_survives_large_samples():
    assert math.isclose(binom_sf(8, 10), 56 / 1024)
    assert 0.0 <= binom_sf(9000, 17000) <= 1.0 and binom_sf(9000, 17000) < 1e-6  # 52.9 % hits of 17,000 is not luck
    assert 0.4 < binom_sf(8500, 17000) < 0.6 and binom_sf(0, 5) == 1.0 and binom_sf(6, 5) == 0.0

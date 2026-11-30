import pandas as pd

from validation.ipo_study import ipo_profile, pooled
from validation.profile import price_profile


def _bars(rows, start="2026-01-05"):
    idx = pd.bdate_range(start, periods=len(rows))
    return pd.DataFrame(rows, columns=["Open", "High", "Low", "Close", "Volume"], index=idx)


def test_one_bar_still_yields_a_profile():
    p = price_profile(_bars([(150, 176, 149, 160, 1000)]))
    assert p["bars"] == 1 and abs(p["day1_intraday"] - (160 / 150 - 1)) < 1e-12 and "ann_vol" not in p


def test_ipo_profile_pop_giveback_and_break_below_offer():
    # offer 100: opens 130, high 140, closes 120; then fades below the offer on day 4 (index 3)
    px = _bars([(130, 140, 125, 120, 900), (118, 119, 105, 110, 400), (108, 109, 101, 102, 300),
                (100, 101, 92, 95, 250), (96, 99, 94, 98, 200), (98, 100, 96, 99, 150), (99, 101, 97, 100, 120)])
    r = ipo_profile(px, offer=100.0)
    assert abs(r["open_pop"] - 0.30) < 1e-12 and abs(r["close_pop"] - 0.20) < 1e-12
    assert abs(r["day1_from_high"] - (120 / 140 - 1)) < 1e-12
    assert r["first_close_below_offer_day"] == 4 and r["days_close_below_offer"] == 3
    assert abs(r["min_low_vs_offer"] - (-0.08)) < 1e-12
    assert abs(r["ret_d2"] - (102 / 120 - 1)) < 1e-12 and r["volume_d5_over_d1"] == 150 / 900
    assert r["window_complete"] is False  # only 7 business days of a 30-day window


def test_split_adjusted_offer_and_pooling():
    px = _bars([(480, 563, 480, 533, 100)])
    r = ipo_profile(px, offer=1455 / 3)  # split-adjusted offer 485
    assert abs(r["open_pop"] - (480 / 485 - 1)) < 1e-12 and r["first_close_below_offer_day"] is None
    agg = pooled([{"open_pop": 0.1}, {"open_pop": 0.3}, {"close_pop": 0.0}])
    assert agg["open_pop"]["n"] == 2 and abs(agg["open_pop"]["mean"] - 0.2) < 1e-12


def test_pooled_by_market_separates_markets():
    from validation.ipo_study import pooled_by_market

    r = [{"market": "US", "open_pop": 0.1}, {"market": "US", "open_pop": 0.3}, {"market": "CN", "open_pop": 4.0}]
    out = pooled_by_market(r)
    assert abs(out["US"]["open_pop"]["mean"] - 0.2) < 1e-12 and out["CN"]["open_pop"]["n"] == 1


def test_ipo_config_has_no_duplicates_and_required_fields():
    import yaml

    from weighting.model import CONFIG_DIR

    rows = yaml.safe_load((CONFIG_DIR / "ipos.yaml").read_text())["ipos"]
    syms = [r["symbol"] for r in rows]
    assert len(syms) == len(set(syms)) >= 17
    assert all(r["offer_price"] > 0 and r["listing_date"] and r["market"] in ("US", "JP", "CN", "HK") for r in rows)

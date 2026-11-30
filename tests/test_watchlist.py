from pathlib import Path

import pytest
import yaml

from weighting.model import CONFIG_DIR, PRIVATE_DIR
from weighting.watchlist import history_tier, load_watchlist

EXAMPLE = CONFIG_DIR / "watchlist.yaml"
REAL = PRIVATE_DIR / "config" / "watchlist.yaml"


def _write(tmp_path: Path, rows: list[dict]) -> Path:
    cfg = yaml.safe_load(EXAMPLE.read_text())
    cfg["watchlist"] = rows
    p = tmp_path / "w.yaml"
    p.write_text(yaml.safe_dump(cfg))
    return p


def test_public_example_loads_and_covers_all_markets():
    wl = load_watchlist(EXAMPLE)
    assert {e.market for e in wl.entries} == {"US", "JP", "CN", "HK"}
    assert all(m in wl.markets for m in ("US", "JP", "CN", "HK"))


@pytest.mark.skipif(not REAL.exists(), reason="private watchlist not present")
def test_real_watchlist_is_consistent():
    wl = load_watchlist(REAL)  # loading already validates markets, suffixes and duplicates
    stocks = [e for e in wl.entries if e.instrument == "stock"]
    assert {e.market for e in stocks} <= {"US", "JP", "CN", "HK"} and len(stocks) >= 4
    assert all(e.instrument == "etf" for e in wl.entries if e.leverage != 1)  # leveraged/inverse products are ETFs
    assert all(e.role == "hedge" for e in wl.entries if e.leverage < 0)
    assert all(e.history in ("full", "short", "new") for e in wl.entries)


def test_rejects_duplicates_and_wrong_suffix(tmp_path):
    ok = {"symbol": "NVDA", "market": "US", "name": "n", "domains": ["x"]}
    with pytest.raises(ValueError, match="duplicate"):
        load_watchlist(_write(tmp_path, [ok, ok]))
    with pytest.raises(ValueError, match="must end with"):
        load_watchlist(_write(tmp_path, [{**ok, "symbol": "8035", "market": "JP"}]))
    with pytest.raises(ValueError, match="no suffix"):
        load_watchlist(_write(tmp_path, [{**ok, "symbol": "BRK.B"}]))
    with pytest.raises(ValueError, match="unknown market"):
        load_watchlist(_write(tmp_path, [{**ok, "market": "EU"}]))


def test_history_tiers():
    assert [history_tier(n) for n in (6, 249, 250, 999, 1000)] == ["new", "new", "short", "short", "full"]


def test_validation_skips_short_history_with_note():
    import numpy as np
    import pandas as pd

    from validation.pipeline import run_validation

    def loader(sym, s, e):
        n = 30 if sym == "NEW" else 400
        idx = pd.bdate_range("2023-01-02", periods=n)
        c = 100 * np.cumprod(1 + np.random.default_rng(0).normal(0, 0.01, n))
        return pd.DataFrame({"Open": c, "Close": c, "High": c, "Low": c, "Volume": 1}, index=idx)

    res = run_validation(["NEW", "OLD"], "2023-01-01", "2025-01-01", loader=loader)
    new = [r for r in res if r["ticker"] == "NEW"]
    assert len(new) == 1 and new[0]["signal"] == "profile" and new[0]["folds"] == 0
    assert new[0]["profile"]["bars"] == 30 and "descriptive" in new[0]["note"]  # kept, not skipped
    assert all(r["note"] == "" for r in res if r["ticker"] == "OLD")


def test_non_us_vix_close_to_close_never_gets_a_prior():
    import numpy as np
    import pandas as pd

    from validation.pipeline import run_validation

    n = 700
    idx = pd.bdate_range("2021-01-04", periods=n)
    rng = np.random.default_rng(5)
    vix_c = 20 * np.cumprod(1 + rng.normal(0, 0.03, n))
    ret = -0.4 * np.r_[0, np.diff(vix_c) / vix_c[:-1]]  # asset reacts to the same-day VIX move (overnight gap)
    c = 100 * np.cumprod(1 + ret[:] * 0 + np.r_[ret[1:], 0] + rng.normal(0, 0.002, n))
    mk = lambda close: pd.DataFrame({"Open": close, "Close": close, "High": close, "Low": close, "Volume": 1}, index=idx)
    data = {"^VIX": mk(vix_c), "XX.T": mk(c)}
    res = run_validation(["XX.T"], "2021-01-01", "2024-01-01", loader=lambda s, a, b: data[s])
    vix = next(r for r in res if r["signal"] == "vix")
    assert vix["suggested_prior"] == 0.0 and "vix_oc" in vix["note"]


def test_missing_symbol_becomes_no_data_note():
    import pandas as pd

    from validation.pipeline import run_validation

    def loader(sym, s, e):
        if sym == "GONE":
            raise ValueError("no data")
        n = 400
        idx = pd.bdate_range("2023-01-02", periods=n)
        return pd.DataFrame({"Open": 1.0, "Close": 1.0, "High": 1.0, "Low": 1.0, "Volume": 1}, index=idx)

    res = run_validation(["GONE"], "2023-01-01", "2025-01-01", loader=loader)
    assert [r["note"] for r in res] == ["no data"] and res[0]["profile"] is None

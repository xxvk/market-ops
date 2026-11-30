"""End-to-end, offline: validate-all on synthetic data, with one planted real effect."""
import numpy as np
import pandas as pd
import yaml

from cli.validate_all import validate_all
from storage import SqliteStore
from tests.test_validation import _px
from weighting.model import CONFIG_DIR, Signal, WeightTable, signal_weight
from weighting.watchlist import load_watchlist


def _loader(planted: str):
    cache = {}

    def load(sym, start, end):
        if sym not in cache:
            seed = sum(map(ord, sym))
            cache[sym] = _px(n=1000, seed=seed, informative=(sym == planted))
        return cache[sym]
    return load


def _fred_csv(url, params):
    idx = pd.bdate_range("2018-01-02", periods=1100)
    v = 3 + np.cumsum(np.random.default_rng(1).normal(0, 0.03, len(idx)))
    return f"observation_date,{params['id']}\n" + "\n".join(f"{d.date()},{x:.3f}" for d, x in zip(idx, v))


def test_validate_all_end_to_end_offline(tmp_path, monkeypatch):
    import weighting.model as m

    monkeypatch.setattr(m, "PRIVATE_DIR", tmp_path)  # the generated weights go to a throwaway private dir
    wl = load_watchlist(CONFIG_DIR / "watchlist.yaml")
    weights = tmp_path / "config" / "weights.generated.yaml"
    md = validate_all("2018-01-01", "2026-12-01", False, tmp_path / "reports", store=SqliteStore(":memory:", use_vec=False),
                      loader=_loader("NVDA"), fred_get=_fred_csv, weights_path=weights, wl=wl)
    text = md.read_text()
    assert "## Verdict by signal" in text and "hypotheses tested" in text and "GDELT" in text
    assert (tmp_path / "reports" / "validate_all_2018-01-01_2026-12-01.json").exists()

    gen = yaml.safe_load(weights.read_text())
    got = {(r["ticker"], r["signal"]) for r in gen["validated"]}
    assert ("NVDA", "gap") in got  # the planted effect survives out-of-sample IC, t and FDR
    assert all(t == "NVDA" for t, _ in got), f"noise tickers must not validate: {got}"

    table = WeightTable.load()  # reads tmp_path/config/weights.generated.yaml through the patched PRIVATE_DIR
    sig = Signal("yfinance_price", "ai_compute", "NVDA", pd.Timestamp("2026-01-01").to_pydatetime(), 1.0)
    w = signal_weight(table, sig, sig.ts)
    assert w == table.validated[("yfinance_price", "NVDA")] > 0
    other = Signal("yfinance_price", "ai_compute", "MU", sig.ts, 1.0)
    assert signal_weight(table, other, sig.ts) == table.source_prior("yfinance_price", "ai_compute") * table.ticker_sensitivity("MU", "ai_compute") if "MU" in table.tickers else True


def test_no_planted_effect_means_nothing_validated(tmp_path):
    wl = load_watchlist(CONFIG_DIR / "watchlist.yaml")
    md = validate_all("2018-01-01", "2026-12-01", False, tmp_path / "r", store=SqliteStore(":memory:", use_vec=False),
                      loader=_loader("none"), fred_get=_fred_csv, weights_path=tmp_path / "w.yaml", wl=wl)
    assert "Validated: 0" in md.read_text() and yaml.safe_load((tmp_path / "w.yaml").read_text())["validated"] == []

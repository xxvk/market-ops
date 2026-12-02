from pathlib import Path

import pandas as pd
import pytest

from portfolio.holdings import (Holding, Position, correlated_pairs, currency_of, exposure, load_positions,
                                to_weights)
from weighting.watchlist import Entry, Watchlist

WL = Watchlist(markets={"US": {"currency": "USD"}, "JP": {"currency": "JPY"}},
               entries=[Entry("NVDA", "US", "NVIDIA", ("ai_compute",)), Entry("MU", "US", "Micron", ("memory_storage",)),
                        Entry("8035.T", "JP", "TEL", ("semi_equipment",))])
ROOT = Path(__file__).resolve().parent.parent


def write(tmp_path, text):
    p = tmp_path / "holdings.yaml"
    p.write_text(text)
    return p


def test_missing_or_empty_file_means_no_holdings(tmp_path):
    assert load_positions(tmp_path / "nope.yaml") == ([], 0.0, "USD")
    assert load_positions(write(tmp_path, "holdings: []\n")) == ([], 0.0, "USD")


def test_positions_cash_and_base_currency_are_read_and_validated(tmp_path):
    pos, cash, base = load_positions(write(tmp_path, "base_currency: usd\ncash: 500\nholdings:\n - {symbol: NVDA, shares: 10}\n"))
    assert pos == [Position("NVDA", 10.0)] and cash == 500.0 and base == "USD"
    for bad in ("holdings:\n - {symbol: A, shares: 0}\n", "holdings:\n - {symbol: A, shares: -5}\n",
                "cash: -1\nholdings: []\n", "holdings:\n - {symbol: A, shares: 1}\n - {symbol: A, shares: 2}\n"):
        with pytest.raises(ValueError):
            load_positions(write(tmp_path, bad))


def test_weights_follow_prices_and_convert_currencies():
    pos = [Position("NVDA", 10), Position("8035.T", 100), Position("MU", 5)]
    prices = {"NVDA": 100.0, "8035.T": 30000.0, "MU": 80.0}  # 1000 USD, 3,000,000 JPY = 20,000 USD at 150, 400 USD
    ccy = {"NVDA": "USD", "8035.T": "JPY", "MU": "USD"}
    h, total, skipped = to_weights(pos, 600.0, prices, {"USD": 1.0, "JPY": 150.0}, ccy)
    assert total == pytest.approx(1000 + 20000 + 400 + 600) and skipped == []
    assert {x.symbol: round(x.weight, 4) for x in h}["8035.T"] == round(20000 / 22000, 4)
    # a price move changes the weights with the same share counts
    h2, _, _ = to_weights(pos, 600.0, {**prices, "NVDA": 400.0}, {"USD": 1.0, "JPY": 150.0}, ccy)
    assert next(x for x in h2 if x.symbol == "NVDA").weight > next(x for x in h if x.symbol == "NVDA").weight


def test_missing_price_or_fx_rate_is_skipped_not_guessed():
    h, total, skipped = to_weights([Position("NVDA", 1), Position("8035.T", 1), Position("MU", 1)], 0.0,
                                   {"NVDA": 100.0, "8035.T": 100.0}, {"USD": 1.0}, {"NVDA": "USD", "8035.T": "JPY", "MU": "USD"})
    assert sorted(skipped) == ["8035.T", "MU"] and total == 100.0 and [x.symbol for x in h] == ["NVDA"]


def test_currency_comes_from_the_symbols_market():
    assert currency_of("8035.T", WL) == "JPY" and currency_of("NVDA", WL) == "USD"


def test_exposure_by_domain_market_and_unmapped():
    ex = exposure([Holding("NVDA", 0.3), Holding("MU", 0.2), Holding("8035.T", 0.1), Holding("ZZZZ", 0.1)], WL, 0.3)
    assert ex["by_domain"]["ai_compute"] == 0.3 and ex["by_market"] == {"US": 0.5, "JP": 0.1}
    assert ex["unmapped"] == ["ZZZZ"] and ex["cash"] == 0.3 and ex["top1"] == 0.3
    assert exposure([], WL)["n"] == 0


def test_correlated_pairs_flags_twin_movers_only():
    idx = pd.bdate_range("2026-01-01", periods=120)
    a = pd.Series(range(120), index=idx).pow(0.5) + 10
    closes = pd.DataFrame({"A": a, "B": a * 2 + (a.diff().fillna(0) ** 2), "C": (pd.Series(range(120), index=idx) % 7) + 5})
    assert [(x, y) for x, y, _ in correlated_pairs(closes, 0.9)] == [("A", "B")]


def test_validation_and_weights_never_see_holdings():
    """The boundary that keeps validation honest: those packages must not import or mention private holdings."""
    for pkg in ("validation", "weighting", "aggregation"):
        for f in (ROOT / pkg).rglob("*.py"):
            text = f.read_text()
            assert "portfolio" not in text and "holdings" not in text, f"{f.relative_to(ROOT)} touches holdings"

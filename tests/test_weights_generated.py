from datetime import datetime

import yaml

from validation.weights_out import write_generated
from weighting.model import Signal, WeightTable, signal_weight

NOW = datetime(2026, 1, 1, 12)


def test_generated_file_only_holds_validated_rows(tmp_path):
    rows = [
        {"source": "yfinance_price", "signal": "gap", "ticker": "AAA", "suggested_prior": 0.6, "oos_ic": 0.06,
         "t_stat": 5.0, "folds": 30, "fdr_q": 0.001, "validated": True},
        {"source": "yfinance_price", "signal": "gap", "ticker": "BBB", "suggested_prior": 0.0, "oos_ic": 0.01,
         "t_stat": 1.0, "folds": 30, "fdr_q": 0.7, "validated": False},
    ]
    path = write_generated(rows, {"n_tests": 2}, tmp_path / "w.yaml")
    data = yaml.safe_load(path.read_text())
    assert [r["ticker"] for r in data["validated"]] == ["AAA"] and data["n_tests"] == 2


def test_validated_prior_replaces_placeholder_not_multiplies(tmp_path, monkeypatch):
    import weighting.model as m

    (tmp_path / "config").mkdir()
    write_generated([{"source": "yfinance_price", "signal": "gap", "ticker": "NVDA", "suggested_prior": 0.5, "oos_ic": 0.05,
                      "t_stat": 5.0, "folds": 30, "fdr_q": 0.001, "validated": True}], {}, tmp_path / "config" / "weights.generated.yaml")
    monkeypatch.setattr(m, "PRIVATE_DIR", tmp_path)
    table = WeightTable.load()
    assert table.validated[("yfinance_price", "NVDA")] == 0.5
    sig = Signal("yfinance_price", "memory_storage", "NVDA", NOW, 1.0)
    assert abs(signal_weight(table, sig, NOW) - 0.5) < 1e-12  # validated value, no placeholder sensitivity mixed in
    other = Signal("yfinance_price", "memory_storage", "MU", NOW, 1.0)
    assert signal_weight(table, other, NOW) == table.source_prior("yfinance_price", "memory_storage") * table.ticker_sensitivity("MU", "memory_storage")

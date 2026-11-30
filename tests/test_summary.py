from validation.multitest import annotate
from validation.summary import group_table, ic_rows, render
from weighting.watchlist import Entry, Watchlist


def _wl():
    return Watchlist({"US": {}, "JP": {}}, [Entry("AAA", "US", "a", ("space",)), Entry("BBB.T", "JP", "b", ("space", "optical"))])


def _row(signal, ticker, ic, t, folds=30, note=""):
    return {"signal": signal, "source": "yfinance_price", "ticker": ticker, "folds": folds, "oos_ic": ic, "t_stat": t,
            "hit_rate": 0.5, "suggested_prior": 0.0, "note": note}


def test_rows_are_split_into_tests_and_diagnostics_and_domains_fan_out():
    price = [_row("gap", "AAA", 0.05, 4.0), _row("vix", "BBB.T", 0.2, 9.0, note="non-US: target includes the overnight gap"),
             {**_row("profile", "NEW", float("nan"), float("nan"), folds=0), "history_days": 5}]
    tests, diag = ic_rows(price, [], [], _wl())
    assert [r["ticker"] for r in tests] == ["AAA"] and {r["signal"] for r in diag} == {"vix", "profile"}
    tests += ic_rows([_row("gap", "BBB.T", -0.04, -2.0)], [], [], _wl())[0]
    g = {x["group"]: x for x in group_table(tests, lambda r: [f"gap / {d}" for d in r["domains"]])}
    assert g["gap / space"]["n"] == 2 and g["gap / optical"]["n"] == 1


def test_render_reports_zero_validated_honestly():
    tests, diag = ic_rows([_row("gap", "AAA", 0.01, 1.0), _row("gap", "BBB.T", -0.02, -1.5)], [], [], _wl())
    info = annotate(tests)
    md = render(tests, diag, info, [], {"run_at": "x", "start": "a", "end": "b", "news": "n", "edgar": "e"})
    assert "Validated: 0" in md and "2 hypotheses tested" in md and "confounded" in md

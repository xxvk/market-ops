from datetime import datetime, timezone

import pandas as pd

from cli.parser import build_parser
from cli.update_cmds import price_symbols, update_daily
from storage import SqliteStore
from validation.data import default_end
from validation.walkforward import MIN_FOLDS, suggest_weight
from validation.multitest import annotate
from weighting.watchlist import Entry, Watchlist


def test_default_end_is_utc_today_and_used_by_every_window_command():
    assert default_end() == datetime.now(timezone.utc).date().isoformat()
    p = build_parser()
    for argv in (["validate", "X"], ["validate-all"], ["edgar", "X"], ["news", "X"], ["polymarket"]):
        assert p.parse_args(argv).end == default_end()


def test_a_huge_t_from_two_folds_is_insufficient_not_tested():
    rows = [{"folds": 2, "oos_ic": 0.18, "t_stat": 427.8}, {"folds": MIN_FOLDS, "oos_ic": 0.1, "t_stat": 8.0}]
    info = annotate(rows)
    assert info["n_tests"] == 1 and rows[0]["validated"] is False and "p_value" not in rows[0]
    assert suggest_weight({"folds": 2, "oos_ic": 0.18, "t_stat": 427.8}) == 0.0


def test_update_daily_covers_benchmarks_and_indexes_and_survives_a_bad_symbol():
    wl = Watchlist({"US": {"benchmark": "SPY"}, "JP": {"benchmark": "^N225"}},
                   [Entry("AAA", "US", "a", ("x",)), Entry("BBB.T", "JP", "b", ("x",))])
    syms = price_symbols(wl)
    assert {"AAA", "BBB.T", "SPY", "^N225", "^VIX", "^VIX3M"} <= set(syms) and len(syms) == len(set(syms))
    seen = []

    def loader(sym, start, end):
        seen.append((sym, end))
        if sym == "AAA":
            raise ValueError("delisted")
        return pd.DataFrame()
    failed = update_daily(SqliteStore(":memory:", use_vec=False), "2026-12-14", loader=loader, wl=wl)
    assert failed == ["AAA (ValueError)"] and len(seen) == len(syms) and {e for _, e in seen} == {"2026-12-14"}

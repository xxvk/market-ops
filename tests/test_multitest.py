import math

from validation.multitest import annotate, bh_adjust, t_pvalue


def test_t_pvalue_matches_known_values():
    assert abs(t_pvalue(2.0, 10) - 0.0734) < 5e-4
    assert abs(t_pvalue(3.0, 2) - 0.0955) < 5e-4  # t=3 over 3 folds is NOT strong
    assert abs(t_pvalue(1.96, 100000) - 0.05) < 1e-3
    assert abs(t_pvalue(-2.0, 10) - t_pvalue(2.0, 10)) < 1e-12 and t_pvalue(0.0, 5) > 0.999


def test_bh_adjust_monotone_and_nan_safe():
    q = bh_adjust([0.01, 0.04, 0.03, float("nan"), 0.5])
    assert math.isnan(q[3]) and abs(q[0] - 0.04) < 1e-12 and abs(q[2] - 0.0533333) < 1e-6 and q[4] == 0.5


def test_annotate_demands_fdr_not_just_t():
    # 40 mediocre rows (t~2, 30 folds, p~0.05) plus one strong row: only the strong one survives FDR
    rows = [{"folds": 30, "oos_ic": 0.02, "t_stat": 2.0} for _ in range(40)]
    rows.append({"folds": 30, "oos_ic": 0.12, "t_stat": 6.0})
    rows.append({"folds": 3, "oos_ic": 0.2, "t_stat": 3.2})  # few folds: high p, must not validate
    rows.append({"folds": 0, "oos_ic": float("nan"), "t_stat": float("nan")})
    info = annotate(rows)
    assert info["n_tests"] == 42 and info["n_validated"] == 1
    assert rows[40]["validated"] and not rows[41]["validated"] and rows[42]["validated"] is False
    assert all(not r["validated"] for r in rows[:40])

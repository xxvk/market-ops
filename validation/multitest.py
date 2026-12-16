"""Multiple-testing control. Every (signal, ticker) row is one hypothesis; with ~100+ of them, some will
look good by luck. p-values come from the Student t of the fold ICs (df = folds - 1), so a t of 3 over 3
folds (p ~ 0.095) no longer passes as if it were over 30 folds. No scipy: incomplete beta by continued fraction."""
from __future__ import annotations

import math

from validation.walkforward import MIN_FOLDS


def _betacf(a: float, b: float, x: float) -> float:
    tiny, qab, qap, qam = 1e-30, a + b, a + 1.0, a - 1.0
    c, d = 1.0, 1.0 - qab * x / qap
    d = 1.0 / (d if abs(d) > tiny else tiny)
    h = d
    for m in range(1, 300):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        d = 1.0 / (d if abs(d) > tiny else tiny)
        c = 1.0 + aa / c
        c = c if abs(c) > tiny else tiny
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        d = 1.0 / (d if abs(d) > tiny else tiny)
        c = 1.0 + aa / c
        c = c if abs(c) > tiny else tiny
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 3e-12:
            break
    return h


def _betai(a: float, b: float, x: float) -> float:
    """Regularised incomplete beta I_x(a, b)."""
    if x <= 0.0 or x >= 1.0:
        return 0.0 if x <= 0.0 else 1.0
    lbeta = math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
    front = math.exp(lbeta + a * math.log(x) + b * math.log(1.0 - x))
    if x < (a + 1.0) / (a + b + 2.0):
        return front * _betacf(a, b, x) / a
    return 1.0 - front * _betacf(b, a, 1.0 - x) / b


def t_pvalue(t: float, df: float) -> float:
    """Two-sided p-value of Student's t."""
    if df < 1 or t != t:
        return float("nan")
    return _betai(df / 2.0, 0.5, df / (df + t * t))


def bh_adjust(pvals: list[float]) -> list[float]:
    """Benjamini-Hochberg adjusted p-values (q-values), same order; NaN stays NaN."""
    idx = [i for i, p in enumerate(pvals) if p == p]
    order = sorted(idx, key=lambda i: pvals[i])
    q, n, prev = [float("nan")] * len(pvals), len(order), 1.0
    for rank in range(n, 0, -1):
        i = order[rank - 1]
        prev = min(prev, pvals[i] * n / rank)
        q[i] = prev
    return q


def annotate(rows: list[dict], alpha: float = 0.05, min_t: float = 3.0) -> dict:
    """Add p, bonferroni, fdr_q and `validated` to IC rows in place. Returns the test count and thresholds.

    validated = out-of-sample IC > 0, t >= min_t, and BH q < alpha across ALL tested rows."""
    tested = [r for r in rows if r.get("folds", 0) >= MIN_FOLDS and r.get("t_stat") == r.get("t_stat")]
    p = [t_pvalue(r["t_stat"], r["folds"] - 1) for r in tested]
    q = bh_adjust(p)
    n = len(tested)
    for r, pv, qv in zip(tested, p, q):
        r.update(p_value=pv, bonferroni=min(1.0, pv * n), fdr_q=qv,
                 validated=bool(r["oos_ic"] > 0 and r["t_stat"] >= min_t and qv < alpha))
    for r in rows:
        r.setdefault("validated", False)
    return {"n_tests": n, "alpha": alpha, "min_t": min_t, "n_validated": sum(r["validated"] for r in rows),
            "expected_false_at_p05": round(0.05 * n, 1)}

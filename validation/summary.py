"""Turn validation results into one comparable table, a domain breakdown, and SUMMARY.md."""
from __future__ import annotations

import math
from collections import defaultdict

from validation.walkforward import MIN_FOLDS
from weighting.watchlist import Watchlist


def ic_rows(price: list[dict], polymarket: list[dict], news: list[dict], wl: Watchlist,
            fred: list[dict] | None = None, wiki: list[dict] | None = None) -> tuple[list[dict], list[dict]]:
    """Normalise every IC result. Returns (tests, diagnostics). Diagnostics are known-untradable or too short
    and are shown but not counted as hypotheses."""
    tests, diag = [], []
    meta = {e.symbol: e for e in wl.entries}
    for r in price:
        e = meta.get(r["ticker"])
        row = {"family": "price", "signal": r["signal"], "source": r["source"], "ticker": r["ticker"],
               "market": e.market if e else "US", "domains": list(e.domains) if e else ["macro"], "note": r.get("note", ""), "directional": True,
               **{k: r[k] for k in ("folds", "oos_ic", "t_stat", "hit_rate", "suggested_prior")}}
        (diag if r["signal"] == "profile" or r.get("note", "").startswith("non-US") else tests).append(row)
    for r in polymarket:
        tests.append({"family": "polymarket", "signal": f"pm_{r['signal']}", "source": "polymarket", "ticker": r["target"],
                      "market": "US" if "." not in r["target"] else "-", "domains": ["macro"], "note": "",
                      **{k: r[k] for k in ("folds", "oos_ic", "t_stat", "hit_rate", "suggested_prior")}})
    families = {"fred": "fred", "wikipedia": "wiki", "finra": "short"}
    for r in news + (fred or []) + (wiki or []):
        e = meta.get(r["ticker"])
        tests.append({"family": families.get(r["source"], "news"), "directional": r.get("directional", True),
                      "signal": r["signal"], "source": r.get("source", "gdelt"), "ticker": r["ticker"],
                      "market": e.market if e else "US", "domains": list(e.domains) if e else [], "note": "",
                      **{k: r[k] for k in ("folds", "oos_ic", "t_stat", "hit_rate", "suggested_prior")}})
    return tests, diag


def _valid(r: dict) -> bool:
    return r.get("folds", 0) >= MIN_FOLDS and r.get("t_stat") == r.get("t_stat")


def group_table(tests: list[dict], key) -> list[dict]:
    """Mean OOS IC per group. Tickers in a group are correlated, so se is indicative only."""
    g: dict = defaultdict(list)
    for r in tests:
        if _valid(r):
            for k in key(r):
                g[k].append(r["oos_ic"])
    out = []
    for k, ics in sorted(g.items()):
        n = len(ics)
        sd = math.sqrt(sum((x - sum(ics) / n) ** 2 for x in ics) / (n - 1)) if n > 1 else float("nan")
        out.append({"group": k, "n": n, "mean_ic": sum(ics) / n, "se": sd / math.sqrt(n) if n > 1 else float("nan"),
                    "share_positive": sum(x > 0 for x in ics) / n})
    return out


def _md(rows: list[list], head: list[str]) -> str:
    line = lambda c: "| " + " | ".join(str(x) for x in c) + " |"
    return "\n".join([line(head), line(["---"] * len(head))] + [line(r) for r in rows])


def verdicts(tests: list[dict], meta: dict) -> list[list]:
    """One conclusion per signal: validated / not validated / insufficient data, with the reason."""
    by: dict = defaultdict(list)
    for r in tests:
        by[r["signal"]].append(r)
    rows = []
    for sig, rs in sorted(by.items()):
        ok = [r for r in rs if _valid(r)]
        val = [r for r in rs if r.get("validated")]
        if not ok:
            verdict = f"insufficient data (fewer than {MIN_FOLDS} folds)"
        elif val:
            verdict = f"VALIDATED on {len(val)}/{len(ok)}: " + ", ".join(r["ticker"] for r in val[:5])
        else:
            best = max(ok, key=lambda r: abs(r["t_stat"]))
            verdict = f"not validated (largest abs(t) {abs(best['t_stat']):.1f} on {best['ticker']}, sign {'+' if best['oos_ic'] > 0 else '-'})"
        rows.append([sig, len(rs), len(ok), f"{sum(r['oos_ic'] > 0 for r in ok)}/{len(ok)}",
                     sum(abs(r["t_stat"]) >= 3 for r in ok), verdict])
    for name, key in (("news tone (GDELT)", "news"), ("FRED macro", "fred"), ("Polymarket", "polymarket"),
                      ("Wikipedia attention", "wiki"), ("Short interest (FINRA)", "short")):
        if meta.get(key, "run") != "run" and not any(r["family"] == key for r in tests):
            rows.append([name, 0, 0, "-", 0, meta[key]])
    if meta.get("extended"):
        rows.append(["pre/post-market", 0, 0, "-", 0, meta["extended"]])
    return rows


def render(tests: list[dict], diag: list[dict], info: dict, edgar: list[dict], meta: dict, docs: list[dict] | None = None,
           filings: dict | None = None, earnings: dict | None = None) -> str:
    ok = sorted((r for r in tests if _valid(r)), key=lambda r: -abs(r["t_stat"]))
    f = lambda x, d=3: "-" if x != x else f"{x:.{d}f}"
    out = [f"# market-ops validation summary", "",
           f"Run: {meta['run_at']} · window {meta['start']} .. {meta['end']} · walk-forward 250 train / 60 test days", "",
           f"**{info['n_tests']} hypotheses tested** (signal × ticker), BH-FDR alpha {info['alpha']}, min t {info['min_t']}. "
           f"By chance alone about {info['expected_false_at_p05']} would look significant at p < 0.05.", "",
           (f"**Validated: {info['n_validated']}.** " + ", ".join(f"{r['signal']}/{r['ticker']}" for r in tests if r.get("validated")))
           if info["n_validated"] else "**Validated: 0. No signal passes out-of-sample IC, t and FDR. Every weight stays a placeholder.**", "",
           "## Verdict by signal", "",
           _md(verdicts(tests, meta), ["signal", "tests", "testable", "IC > 0", "abs(t) >= 3", "verdict"]), "",
           "## Strongest rows by abs(t) (positive and negative; signs are fixed in advance, negative is not flipped)", "",
           _md([[r["signal"], r["ticker"], r["market"], r["folds"], f(r["oos_ic"]), f(r["t_stat"], 2),
                 f(r.get("p_value", float("nan")), 4), f(r.get("fdr_q", float("nan")), 3), "yes" if r.get("validated") else ""]
                for r in ok[:15]], ["signal", "ticker", "mkt", "folds", "oos IC", "t", "p", "FDR q", "validated"]), "",
           "## Mean OOS IC by signal and market", "",
           _md([[g["group"], g["n"], f(g["mean_ic"]), f(g["se"]), f"{g['share_positive']:.0%}"]
                for g in group_table(tests, lambda r: [f"{r['signal']} / {r['market']}"])],
               ["signal / market", "n", "mean IC", "se", "IC > 0"]), "",
           "## Mean OOS IC by signal and domain (domain tags from the watchlist; indicative only)", "",
           _md([[g["group"], g["n"], f(g["mean_ic"]), f(g["se"]), f"{g['share_positive']:.0%}"]
                for g in group_table(tests, lambda r: [f"{r['signal']} / {d}" for d in r["domains"]])],
               ["signal / domain", "n", "mean IC", "se", "IC > 0"]), "",
           "Domain and market are confounded (e.g. semi_equipment is mostly Japanese names), so a domain gap here is not yet "
           "evidence that a source weighs differently by domain; compare within one market once there is more data.", ""]
    short = [r for r in diag if r["signal"] == "profile"]
    if short:
        out += ["## Too young for walk-forward (profile only, see `validate --watchlist` and `ipo`)", "",
                ", ".join(f"{r['ticker']}" for r in short), ""]
    skipped = [r for r in diag if r["signal"] != "profile"]
    if skipped:
        out += [f"Not counted as hypotheses: {len(skipped)} non-US `vix` rows (target includes the overnight gap; see `vix_oc`).", ""]
    if edgar:
        out += ["## EDGAR 8-K reaction size (event study, magnitude only, not a predictive signal)", "",
                _md([[r["ticker"], r["item"], r["n"], f(r["ratio"], 2), f(r["t_stat"], 1)] for r in edgar if r["t_stat"] >= 3][:12],
                    ["ticker", "item", "n", "ratio vs normal", "t"]), ""]
    if docs:
        scored = sorted((r for r in docs if r["status"] == "scored"), key=lambda r: -abs(r["t_signed"]))
        out += ["## Document sources (feeds, archives): reaction around publication", "",
                f"{len(scored)} source/ticker pairs have enough event days to score; {len(docs) - len(scored)} are still collecting. "
                "Window close(d-1) to close(d+1), market-adjusted; `size` = |AR| vs normal days, `drift` = mean signed AR.", ""]
        if scored:
            out += [_md([[r["source"], r["ticker"], r["n_days"], f(r["ratio"], 2), f(r["t_abs"], 1), f"{r['mean_ar']:+.2%}",
                          f(r["t_signed"], 1), f(r.get("fdr_q_signed", float("nan")), 3)] for r in scored[:12]],
                         ["source", "ticker", "event days", "size ratio", "t(size)", "drift", "t(drift)", "FDR q"]), ""]
        coll = sorted((r for r in docs if r["status"] != "scored"), key=lambda r: -r["n_days"])[:8]
        out += ["Collecting (event days so far): " + ", ".join(f"{r['source']}/{r['ticker']} {r['n_days']}" for r in coll), ""]
    if filings and filings.get("pooled"):
        pooled = filings["pooled"]
        out += ["## Exchange announcements (CN cninfo, HK HKEXnews, JP EDINET): reaction size by type (magnitude only)", "",
                f"{len(pooled)} source/type groups tested, BH-FDR across them. `ratio` = mean |AR| on announcement days vs each "
                "ticker's normal days (1.0 = no effect); same-day events across tickers are correlated, so treat t as a screen. "
                "Direction is not scored.", "",
                _md([[r["source"].replace("filing:", ""), r["type"], r["n"], f(r["ratio"], 2), f(r["t"], 1), f(r["fdr_q"], 3),
                      f(r["ratio_vol"], 2), f(r["fdr_q_vol"], 3)] for r in pooled[:15]],
                    ["source", "type", "events", "ratio vs normal", "t", "FDR q", "ratio, vol-controlled", "FDR q (vol)"]), "",
                "`vol-controlled` divides each event's |AR| by the ticker's trailing 60-session vol first; a result that survives "
                "only without it may be a calm-or-stormy-period effect.", ""]
    if earnings and earnings.get("rows"):
        rows = [r for r in earnings["rows"] if r["tested"]]
        out += ["## Earnings surprise: does a beat lift the price and a miss sink it? (sign fixed in advance)", "",
                f"{earnings['n_events']} reports of {earnings['n_symbols']} names; {earnings['n_tests']} groups with at least "
                f"{earnings['min_events']} events are tested, BH-FDR across them. `IC` = rank correlation of the surprise with the "
                "market-adjusted close(d-1) to close(d+1) return; `hit` = share of reports where the price moved the way the "
                "surprise pointed. Reports cluster in earnings season, so read t as a screen. A negative result is reported, "
                "never flipped.", "",
                _md([[f"{r['group']}:{r['key']}", r["n"], f(r["ic"], 3), f(r["t"], 1), f(r["fdr_q"], 3), f(r["hit_rate"], 2),
                      f(r["fdr_q_hit"], 3), f"{r['spread']:+.2%}"] for r in rows],
                     ["group", "events", "IC", "t", "FDR q", "hit", "FDR q (hit)", "beat minus miss"]), ""]
    out += ["## Not covered in this run", "",
            "- Earnings: " + meta.get("earnings", "n/a"), "- GDELT news tone: " + meta["news"], "- FRED macro: " + meta.get("fred", "n/a"), "- EDGAR: " + meta["edgar"],
            "- Pre/post-market signal: " + meta.get("extended", "n/a"),
            "- Recency half-life and corroboration boost are untested placeholders (need minute-level news).",
            "- ticker_sensitivity by domain needs domain-tagged news; not estimable from prices alone."]
    return "\n".join(out) + "\n"

"""CLI: `pplx-usage`, `pplx-ask`, `pplx-brief`: guarded Perplexity queries through `pwm`. Research aid only (see ingestion/pplx.py)."""
from __future__ import annotations

import yaml

from weighting.model import PRIVATE_DIR, config_path


def _setup():
    from ingestion.pplx_budget import Budget, Ledger
    from storage import SqliteStore

    cfg = yaml.safe_load(config_path("pplx.yaml").read_text())
    budget = Budget(Ledger(PRIVATE_DIR / "data" / "pplx_ledger.jsonl"), cfg.get("budget"))
    return cfg, budget, SqliteStore(use_vec=False), PRIVATE_DIR / "data" / "pplx"


def pplx_usage() -> None:
    from ingestion.pplx_budget import remaining_pro

    cfg, budget, _, _ = _setup()
    left, lim = remaining_pro(), budget.limits
    print(f"Pro Search left: {left if left is not None else 'unreadable'}   reserve floor: {lim['reserve_floor']}"
          f"   today (ledger): {budget.ledger.today()}/{lim['max_per_day']}   per-run cap: {lim['max_per_run']}")


def _run(items: list[tuple[str, str, str]], source: str | None, model: str | None, dry: bool) -> None:
    from ingestion.pplx import ask_and_store

    cfg, budget, store, body_dir = _setup()
    d = cfg.get("defaults", {})
    model, source = model or d.get("model", "sonar"), source or d.get("source", "web")
    if dry:
        print(f"dry run: {len(items)} queries would cost {len(items)} Pro Search (cap per run {budget.limits['max_per_run']})")
        for task, prompt, _ in items:
            print(f"  [{task}] {prompt[:100]}")
        return
    for task, prompt, tickers in items:
        r = ask_and_store(store, budget, task, prompt, tickers=tickers, model=model, source=source, body_dir=body_dir)
        if not r["ok"]:
            print(f"STOP [{task}] {r['reason']}")
            break
        print(f"[{task}] {tickers or '-'}  ({r['reason']}, {len(r['citations'])} citations)\n{r['answer']}\n")


def pplx_ask(prompt: str, tickers: str, source: str | None, model: str | None, dry: bool) -> None:
    _run([("ask", prompt, tickers.upper())], source, model, dry)


def pplx_brief(symbols: list[str], market: str | None, source: str | None, dry: bool, size: int | None = None,
               force: bool = False) -> None:
    from datetime import datetime, timezone

    from ingestion.pplx import ask_and_store
    from ingestion.pplx_brief import batches, build_prompt, fresh_symbols, parse_items, store_items
    from weighting.watchlist import load_watchlist

    cfg, budget, store, body_dir = _setup()
    wl = load_watchlist()
    picked = [e for e in wl.entries if (e.symbol in symbols if symbols else market and e.market == market.upper())]
    if not picked:
        raise SystemExit("pplx-brief needs symbols (e.g. NVDA PLTR) or --market US|JP|CN|HK")
    now = datetime.now(timezone.utc)
    skip = set() if force else fresh_symbols(store, now, cfg.get("brief_min_hours", 12))
    todo = [e for e in picked if e.symbol not in skip]
    groups = batches(todo, size or cfg.get("brief_batch_size", 5))
    print(f"{len(picked)} tickers, {len(picked) - len(todo)} fresh (skipped), {len(groups)} queries")
    if dry:
        for g in groups:
            print(f"  [{g[0].market}] {', '.join(e.symbol for e in g)}")
        return
    for g in groups:
        syms = [e.symbol for e in g]
        r = ask_and_store(store, budget, "brief_batch", build_prompt(cfg["tasks"]["brief_batch"], g), tickers=",".join(syms),
                          model=cfg.get("defaults", {}).get("model", "sonar"), source=source or "finance", body_dir=body_dir)
        if not r["ok"]:
            print(f"STOP {r['reason']}")
            break
        items, missing = parse_items(r["answer"], syms)
        n = store_items(store, items, r["doc"]["known_at"], r["doc"]["body_path"])
        print(f"[{g[0].market}] {n} items ({r['reason']})" + (f"  UNPARSED: {','.join(missing)}" if missing else ""))
        for i in items:
            if i["materiality"]:
                print(f"  {i['symbol']:8} m{i['materiality']} d{i['direction']:+d} {i['event_type']:10} {i['summary'][:90]}")

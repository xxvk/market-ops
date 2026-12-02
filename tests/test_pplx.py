import json
import subprocess
from datetime import datetime, timezone

from ingestion.pplx import ask_and_store, build_args
from ingestion.pplx_budget import Budget, Ledger, remaining_pro
from storage import SqliteStore

NOW = datetime(2026, 12, 1, 9, 0, tzinfo=timezone.utc)
USAGE = "│ Pro Search          │       {n} │\n"


def fake(left=150, answer="Palantir beat.[1]", rc=0, calls=None):
    def run(args):
        if calls is not None:
            calls.append(args)
        if args[1] == "usage":
            return subprocess.CompletedProcess(args, 0, USAGE.format(n=left), "")
        out = json.dumps({"answer": answer, "citations": ["https://ex.com/a"]})
        return subprocess.CompletedProcess(args, rc, out if rc == 0 else "", "boom" if rc else "")
    return run


def setup(tmp_path, runner, **lim):
    return SqliteStore(tmp_path / "t.db", use_vec=False), Budget(Ledger(tmp_path / "l.jsonl"), lim, runner)


def test_usage_parse_and_fail_closed():
    assert remaining_pro(fake(left=42)) == 42
    assert remaining_pro(lambda a: subprocess.CompletedProcess(a, 1, "", "err")) is None


def test_stores_research_doc_hidden_from_default_queries(tmp_path):
    run = fake()
    store, b = setup(tmp_path, run)
    r = ask_and_store(store, b, "brief", "PLTR news?", tickers="PLTR", runner=run, now=NOW, body_dir=tmp_path / "b")
    assert r["ok"] and r["doc"]["kind"] == "research" and r["doc"]["known_at"] == "2026-12-01T09:00:00Z"
    assert store.documents() == []  # never visible to validation / scorecards
    assert len(store.documents(kinds=("research",))) == 1 and len(list((tmp_path / "b").iterdir())) == 1
    assert Ledger(tmp_path / "l.jsonl").today(NOW) == 1


def test_reserve_floor_blocks_without_calling_ask(tmp_path):
    calls = []
    run = fake(left=100, calls=calls)
    store, b = setup(tmp_path, run, reserve_floor=100)
    r = ask_and_store(store, b, "t", "q", runner=run, now=NOW)
    assert not r["ok"] and "reserve floor" in r["reason"] and all(c[1] == "usage" for c in calls)


def test_per_run_and_per_day_caps(tmp_path):
    run = fake()
    store, b = setup(tmp_path, run, max_per_run=2, max_per_day=5, reserve_floor=0)
    res = [ask_and_store(store, b, "t", f"q{i}", runner=run, now=NOW)["ok"] for i in range(3)]
    assert res == [True, True, False]
    _, b2 = setup(tmp_path, run, max_per_run=9, max_per_day=2, reserve_floor=0)
    assert not ask_and_store(store, b2, "t", "q9", runner=run, now=NOW)["ok"]  # ledger already holds 2 today


def test_failure_counts_against_run_and_stores_nothing(tmp_path):
    run = fake(rc=1)
    store, b = setup(tmp_path, run, reserve_floor=0)
    r = ask_and_store(store, b, "t", "q", runner=run, now=NOW)
    assert not r["ok"] and b.used_this_run == 1 and store.documents(kinds=("research",)) == []


def test_only_plain_ask_is_ever_built():
    a = build_args("q", "sonar", "finance")
    assert a[:2] == ["pwm", "ask"] and "research" not in a and "council" not in a
    try:
        build_args("q", source="pitchbook_mcp_cashmere")
        assert False
    except ValueError:
        pass


def test_weekly_cap_uses_trailing_seven_days(tmp_path):
    from datetime import timedelta
    run = fake()
    store, b = setup(tmp_path, run, max_per_week=2, max_per_day=9, reserve_floor=0)
    old = NOW - timedelta(days=8)
    b.ledger.append({"ts": old.strftime("%Y-%m-%dT%H:%M:%SZ"), "ok": True})  # outside the window: ignored
    assert ask_and_store(store, b, "t", "a", runner=run, now=NOW)["ok"]
    assert ask_and_store(store, b, "t", "b", runner=run, now=NOW)["ok"]
    r = ask_and_store(store, b, "t", "c", runner=run, now=NOW)
    assert not r["ok"] and "per-week" in r["reason"]

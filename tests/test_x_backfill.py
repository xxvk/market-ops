import json
from datetime import date, datetime, timezone

from ingestion.x_backfill import backfill, load_checkpoint
from storage import SqliteStore

NOW = datetime(2026, 12, 1, tzinfo=timezone.utc)
CFG = {"handle": "acct"}


def post(i, day):
    return json.dumps({"kind": "tweet", "id": str(i), "text": f"p{i}", "created_at": f"{day}T10:00:00Z", "url": "u",
                       "entities": {"cashtags": []}})


def fake_search(per_day, fail_on=None):
    """Search over a fake archive: `per_day` posts on every day; honours since/until and the -n limit."""
    calls = []

    def run(query, limit):
        calls.append(query)
        a, b = (date.fromisoformat(q.split(":")[1]) for q in query.split() if q.startswith(("since:", "until:")))
        if fail_on and a <= fail_on < b:
            return json.dumps({"kind": "error", "reason": "rate limited"}), 5
        out, d = [], a
        while d < b:
            out += [post(f"{d}-{k}", d) for k in range(per_day)]
            d = date.fromordinal(d.toordinal() + 1)
        return "\n".join(out[:limit]), 0

    run.calls = calls
    return run


def test_walks_back_to_start_without_gaps_or_duplicates():
    s = SqliteStore(":memory:", use_vec=False)
    r = backfill(s, CFG, fake_search(2), {}, date(2026, 11, 1), date(2026, 11, 11), days=3, now=NOW)
    n = s.conn.execute("SELECT COUNT(*), COUNT(DISTINCT sha256) FROM documents").fetchone()
    assert n == (20, 20) and r["error"] is None and r["done_down_to"] == date(2026, 11, 1)
    again = backfill(s, CFG, fake_search(2), {}, date(2026, 11, 1), date(2026, 11, 11), days=3, now=NOW, resume=False)
    assert again["added"] == 0  # rerun is idempotent


def test_error_keeps_checkpoint_and_resume_finishes_the_job():
    s = SqliteStore(":memory:", use_vec=False)
    r = backfill(s, CFG, fake_search(2, fail_on=date(2026, 11, 5)), {}, date(2026, 11, 1), date(2026, 11, 11), days=3, now=NOW)
    assert r["error"] == "rate limited" and load_checkpoint(s, "acct") > date(2026, 11, 5)  # did not pass the hole
    ok = backfill(s, CFG, fake_search(2), {}, date(2026, 11, 1), date(2026, 11, 11), days=3, now=NOW)
    assert ok["error"] is None and s.conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0] == 20


def test_busy_window_is_split_and_a_busy_single_day_is_flagged():
    s = SqliteStore(":memory:", use_vec=False)
    r = backfill(s, CFG, fake_search(5), {}, date(2026, 11, 1), date(2026, 11, 5), days=4, cap=8, now=NOW)
    assert r["splits"] >= 2 and r["capped_days"] == [] and s.conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0] == 20
    s2 = SqliteStore(":memory:", use_vec=False)
    r2 = backfill(s2, CFG, fake_search(5), {}, date(2026, 11, 1), date(2026, 11, 3), days=1, cap=5, now=NOW)
    assert len(r2["capped_days"]) == 2


def test_checkpoint_is_the_latest_saved_row_not_an_arbitrary_one():
    s = SqliteStore(":memory:", use_vec=False)
    for ts, d in (("2026-12-01T10:00:00Z", "2026-11-29"), ("2026-12-01T10:05:00Z", "2026-11-20"), ("2026-12-01T10:03:00Z", "2026-11-25")):
        s.conn.execute("INSERT INTO reports VALUES (?,?,?,?)", ("x_backfill_acct", "x_backfill", ts, json.dumps({"done_down_to": d})))
    assert load_checkpoint(s, "acct") == date(2026, 11, 20)


def test_wait_seconds_reads_the_reset_time_from_the_message():
    from ingestion.x_backfill import wait_seconds

    assert wait_seconds("rate limited; the window resets at 15:43:11 (in 12m36s); slow down") == 12 * 60 + 36 + 20
    assert wait_seconds("(in 45s)") == 65 and wait_seconds("no hint here") == 920
    assert wait_seconds("(in 3h2m1s)") == 1200  # capped


def test_loop_sleeps_through_rate_limits_then_finishes():
    from ingestion.x_backfill import backfill_until_done

    s, sleeps, state = SqliteStore(":memory:", use_vec=False), [], {"n": 0}
    inner = fake_search(2)

    def flaky(query, limit):
        state["n"] += 1
        if state["n"] in (3, 6):  # two rate limits along the way
            return json.dumps({"kind": "error", "reason": "rate limited (in 1m0s)"}), 5
        return inner(query, limit)

    r = backfill_until_done(s, CFG, flaky, {}, date(2026, 11, 1), date(2026, 11, 11), days=2, now=NOW,
                            sleep=sleeps.append, log=lambda m: None)
    assert r["finished"] and len(sleeps) == 2 and s.conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0] == 20


def test_loop_gives_up_on_other_errors_and_when_stuck():
    from ingestion.x_backfill import backfill_until_done

    s, sleeps = SqliteStore(":memory:", use_vec=False), []
    auth = lambda q, n: (json.dumps({"kind": "error", "reason": "not logged in"}), 5)
    assert not backfill_until_done(s, CFG, auth, {}, date(2026, 11, 1), date(2026, 11, 5), sleep=sleeps.append,
                                   log=lambda m: None)["finished"] and sleeps == []
    limited = lambda q, n: (json.dumps({"kind": "error", "reason": "rate limited (in 1m0s)"}), 5)
    r = backfill_until_done(s, CFG, limited, {}, date(2026, 11, 1), date(2026, 11, 5), sleep=sleeps.append, log=lambda m: None)
    assert not r["finished"] and len(sleeps) <= 3  # stuck detector, not an endless loop

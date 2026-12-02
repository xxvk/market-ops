import json
from datetime import datetime, timezone

from ingestion.ticker_rules import build_rules
from ingestion.x_posts import parse_timeline, sync_account
from storage import SqliteStore
from weighting.watchlist import Entry

NOW = datetime(2026, 11, 30, 12, 0, tzinfo=timezone.utc)
RULES = build_rules([Entry("NVDA", "US", "NVIDIA", ("ai",), gdelt_query="NVIDIA", aliases=("Jensen Huang",))])


def tw(i, text, at, quote=False, tags=()):
    return json.dumps({"kind": "tweet", "id": i, "text": text, "created_at": at, "url": f"https://x.com/a/status/{i}",
                       "is_quote": quote, "entities": {"cashtags": list(tags)}})


OUT = "\n".join([
    tw("1", "New $IREN capacity, NVIDIA GPUs", "2026-11-30T10:00:00Z", tags=["IREN"]),
    tw("2", "Old call on $nbis", "2026-11-10T10:00:00Z", quote=True, tags=["nbis"]),
    tw("3", "RT @someone: hello $MU", "2026-11-30T11:00:00Z", tags=["MU"]),
    tw("4", "no tickers here", "2026-11-30T09:00:00Z"),
    "not json",
])


def run_ok(handle, limit):
    return OUT, 0


def test_parse_keeps_posts_and_reports_error_with_partial_output():
    posts, err = parse_timeline(OUT + "\n" + json.dumps({"kind": "error", "reason": "rate limited by X"}))
    assert [p["id"] for p in posts] == ["1", "2", "3", "4"] and err == "rate limited by X"
    assert posts[1]["is_quote"] and posts[1]["cashtags"] == ["NBIS"]


def test_sync_stores_forward_vs_late_and_skips_retweets():
    s = SqliteStore(":memory:", use_vec=False)
    r = sync_account(s, {"handle": "@Alea"}, run_ok, RULES, now=NOW)
    assert (r["fetched"], r["added"], r["late"], r["quotes"], r["tagged"], r["error"]) == (4, 3, 1, 1, 2, None)
    rows = {d["url"][-1]: d for d in s.documents(kinds=("tweet", "late"), source="x:alea")}
    assert rows["1"]["kind"] == "tweet" and rows["2"]["kind"] == "late" and "3" not in rows
    assert rows["1"]["tickers"] == "IREN,NVDA"  # cashtag plus alias rule
    assert rows["2"]["title"].startswith("quote: ") and rows["2"]["tickers"] == "NBIS"


def test_known_at_is_first_seen_never_post_time_and_resync_is_idempotent():
    s = SqliteStore(":memory:", use_vec=False)
    sync_account(s, {"handle": "a"}, run_ok, RULES, now=NOW)
    assert all(d["known_at"] == "2026-11-30T12:00:00Z" for d in s.documents(kinds=("tweet", "late")))
    again = sync_account(s, {"handle": "a"}, run_ok, RULES, now=datetime(2026, 12, 1, tzinfo=timezone.utc))
    assert again["added"] == 0


def test_cli_failure_without_posts_reports_an_error():
    s = SqliteStore(":memory:", use_vec=False)
    r = sync_account(s, {"handle": "a"}, lambda h, n: ("", 5), RULES, now=NOW)
    assert r["fetched"] == 0 and r["error"] == "x exited with code 5"

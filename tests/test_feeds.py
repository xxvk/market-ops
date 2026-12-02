from datetime import datetime, timezone

from ingestion.feeds import parse_feed, sync_feed
from ingestion.ticker_rules import build_rules, tickers_for
from storage import SqliteStore
from weighting.watchlist import Entry

RSS = """<?xml version="1.0"?><rss version="2.0"><channel><title>x</title>
<item><title>Nvidia unveils new chip</title><link>https://ex.com/a</link><guid>g-a</guid>
<pubDate>Mon, 30 Nov 2026 11:30:00 +0000</pubDate><description>&lt;p&gt;Jensen talks &lt;b&gt;GPUs&lt;/b&gt;&lt;/p&gt;</description></item>
<item><title>Old story about Micron</title><link>https://ex.com/b</link><pubDate>Fri, 20 Nov 2026 08:00:00 +0000</pubDate></item>
<item><title>No date here</title><link>https://ex.com/c</link></item></channel></rss>"""
ATOM = """<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>Atom post</title><id>tag:1</id>
<link href="https://ex.com/atom"/><updated>2026-11-30T09:15:00Z</updated><summary>Apple event</summary></entry></feed>"""

RULES = build_rules([Entry("NVDA", "US", "NVIDIA", ("ai",), gdelt_query="NVIDIA", aliases=("Jensen Huang",)),
                     Entry("MU", "US", "Micron", ("mem",), gdelt_query="Micron Technology", aliases=("Micron",)),
                     Entry("8035.T", "JP", "Tokyo Electron", ("eq",), gdelt_query="Tokyo Electron")])
NOW = datetime(2026, 11, 30, 12, 0, tzinfo=timezone.utc)


def test_parse_rss_and_atom():
    a = parse_feed(RSS)
    assert [i["title"] for i in a] == ["Nvidia unveils new chip", "Old story about Micron", "No date here"]
    assert a[0]["published"] == "2026-11-30T11:30:00Z" and a[0]["summary"] == "Jensen talks GPUs" and a[2]["published"] is None
    b = parse_feed(ATOM)[0]
    assert b["link"] == "https://ex.com/atom" and b["published"] == "2026-11-30T09:15:00Z" and b["guid"] == "tag:1"


def test_ticker_rules_names_aliases_cashtags_and_boundaries():
    assert tickers_for("Nvidia and $MU rally", RULES) == ["MU", "NVDA"]
    assert tickers_for("Jensen Huang keynote", RULES) == ["NVDA"]
    assert tickers_for("Tokyo Electron beats", RULES) == ["8035.T"]
    assert tickers_for("a nvidiaX cousin, $MUCH ado", RULES) == []  # no partial-word hits
    assert tickers_for("anything", RULES, fixed=["AAPL"]) == ["AAPL"]


def test_sync_marks_late_items_and_never_trusts_publisher_time_for_known_at():
    s = SqliteStore(":memory:", use_vec=False)
    r = sync_feed(s, {"name": "t", "url": "u", "tickers": ["AAPL"]}, lambda u: RSS, RULES, now=NOW)
    assert r == {"feed": "t", "items": 3, "added": 3, "late": 1}
    rows = {d["title"]: d for d in s.documents(kinds=("news", "late"))}
    assert rows["Nvidia unveils new chip"]["kind"] == "news" and rows["Nvidia unveils new chip"]["known_at"] == "2026-11-30T12:00:00Z"
    assert rows["Old story about Micron"]["kind"] == "late" and rows["No date here"]["kind"] == "late"
    assert rows["Nvidia unveils new chip"]["tickers"] == "AAPL,NVDA"
    assert [d["title"] for d in s.documents()] == ["Nvidia unveils new chip"]  # event studies skip late items


def test_resync_does_not_duplicate_or_move_known_at():
    s = SqliteStore(":memory:", use_vec=False)
    cfg = {"name": "t", "url": "u"}
    sync_feed(s, cfg, lambda u: RSS, RULES, now=NOW)
    again = sync_feed(s, cfg, lambda u: RSS, RULES, now=datetime(2026, 12, 5, tzinfo=timezone.utc))
    assert again["added"] == 0 and s.documents()[0]["known_at"] == "2026-11-30T12:00:00Z"

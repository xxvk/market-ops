import json

import pandas as pd

from ingestion.company_events import sync_earnings, sync_insiders
from storage import SqliteStore


def test_earnings_are_stored_in_utc_and_updated_when_reported():
    s = SqliteStore(":memory:", use_vec=False)
    idx = pd.DatetimeIndex(["2026-11-05 16:00"]).tz_localize("America/New_York")
    pending = pd.DataFrame({"EPS Estimate": [0.14], "Reported EPS": [float("nan")], "Surprise(%)": [float("nan")]}, index=idx)
    sync_earnings(s, "AAA", lambda sym: pending)
    reported = pending.assign(**{"Reported EPS": [0.17], "Surprise(%)": [18.6]})
    sync_earnings(s, "AAA", lambda sym: reported)
    assert s.conn.execute("SELECT * FROM earnings").fetchall() == [("AAA", "2026-11-05T21:00:00Z", 0.14, 0.17, 18.6)]
    assert sync_earnings(s, "BBB", lambda sym: pd.DataFrame()) == 0


def test_insider_rows_are_parsed_and_not_duplicated():
    row = {"insider": "DOE JANE", "relation": "Director", "lastDate": "11/20/2026", "transactionType": "Automatic Sell",
           "ownType": "Direct", "sharesTraded": "1,000", "lastPrice": "$12.50", "sharesHeld": "158,092"}
    seen = []

    def get(url):
        seen.append(url)
        return json.dumps({"data": {"transactionTable": {"table": {"rows": [row, {**row, "sharesTraded": ""}]}}}})

    s = SqliteStore(":memory:", use_vec=False)
    assert sync_insiders(s, "BRK-B", get) == 1 and "BRK.B" in seen[0]
    assert sync_insiders(s, "BRK-B", get) == 0
    assert s.conn.execute("SELECT date,shares,price,held FROM insider_trades").fetchone() == ("2026-11-20", 1000.0, 12.5, 158092.0)
    assert sync_insiders(s, "CCC", lambda u: json.dumps({"data": None})) == 0

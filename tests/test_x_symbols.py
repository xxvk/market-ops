from ingestion import x_symbols
from storage import SqliteStore
from validation.doc_events import DEFAULT_CLOSE, DEFAULT_TZ
from validation.x_calls import compile_lexicon, extract_calls
from weighting.watchlist import benchmark_for, market_of

ALIASES, IGNORE = {"SIVE": "SIVE.ST", "HPS": "HPS-A.TO"}, {"KOSPI"}


def test_cashtags_get_their_exchange_and_words_are_dropped():
    assert x_symbols.resolve("SIVE", ALIASES, IGNORE) == "SIVE.ST" and x_symbols.resolve("MRVL", ALIASES, IGNORE) == "MRVL"
    assert x_symbols.resolve("KOSPI", ALIASES, IGNORE) is None
    s = SqliteStore(":memory:", use_vec=False)
    s.add_documents([{"sha256": str(i), "source": "x:a", "kind": "tweet", "known_at": "2026-12-01T00:00:00Z",
                      "tickers": t} for i, t in enumerate(["SIVE,KOSPI", "SIVE,HPS", "MRVL"])])
    assert x_symbols.mentioned(s, ALIASES, IGNORE) == {"SIVE.ST": 2, "HPS-A.TO": 1, "MRVL": 1}


def test_calls_use_the_resolved_symbol():
    lex = compile_lexicon({"bullish": [r"\bbuy\b"], "bearish": [r"\bsell\b"]})
    docs = [{"tickers": "SIVE,KOSPI", "snippet": "buy this", "published_at": "2026-01-02T00:00:00Z", "source": "x:a"}]
    calls, _ = extract_calls(docs, lex, symbols=(ALIASES, IGNORE))
    assert [c["ticker"] for c in calls] == ["SIVE.ST"]


def test_foreign_listings_are_not_scored_like_us_stocks():
    cases = {"SIVE.ST": ("SE", "^OMX"), "IQE.L": ("UK", "^FTSE"), "SOI.PA": ("EU", "^STOXX50E"), "3006.TW": ("TW", "^TWII"),
             "LYC.AX": ("AU", "^AXJO"), "HPS-A.TO": ("CA", "^GSPTSE"), "6315.T": ("JP", "^N225"), "MRVL": ("US", "SPY")}
    for sym, (market, bench) in cases.items():
        assert (market_of(sym), benchmark_for(sym, {})) == (market, bench), sym
        assert market in DEFAULT_TZ and market in DEFAULT_CLOSE

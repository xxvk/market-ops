-- Kept D1-compatible (D1 is SQLite): same file can be applied to Cloudflare D1.
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);

-- News, tweets, filings. Large raw text lives in body_path (local file / R2 key), not here.
CREATE TABLE IF NOT EXISTS documents (
  id INTEGER PRIMARY KEY,
  sha256 TEXT NOT NULL UNIQUE,          -- dedupe key (content or url hash)
  source TEXT NOT NULL,                 -- e.g. sec_edgar, gdelt, finnhub_news
  kind TEXT NOT NULL,                   -- news | tweet | filing | other
  url TEXT, title TEXT, snippet TEXT,
  published_at TEXT, fetched_at TEXT NOT NULL,
  tickers TEXT,                         -- comma separated
  body_path TEXT,
  known_at TEXT                         -- when we could have acted on it: first-seen time for feeds, publication time for archives
);
CREATE INDEX IF NOT EXISTS ix_documents_time ON documents(published_at);
CREATE INDEX IF NOT EXISTS ix_documents_source ON documents(source, published_at);

CREATE TABLE IF NOT EXISTS signals (
  source TEXT NOT NULL, domain TEXT NOT NULL, ticker TEXT NOT NULL,
  ts TEXT NOT NULL, score REAL NOT NULL, event_id TEXT NOT NULL DEFAULT '',
  PRIMARY KEY (source, domain, ticker, ts, event_id)
);
CREATE INDEX IF NOT EXISTS ix_signals_ticker ON signals(ticker, ts);

CREATE TABLE IF NOT EXISTS pm_markets (
  token TEXT PRIMARY KEY, question TEXT, query TEXT,
  start TEXT, end TEXT, volume REAL, closed INTEGER
);
CREATE TABLE IF NOT EXISTS pm_prices (
  token TEXT NOT NULL, ts TEXT NOT NULL, p REAL NOT NULL,
  PRIMARY KEY (token, ts)
);

CREATE TABLE IF NOT EXISTS reports (
  name TEXT NOT NULL, kind TEXT NOT NULL, created_at TEXT NOT NULL, payload TEXT NOT NULL,
  PRIMARY KEY (name, created_at)
);

-- Intraday bars (1m/2m/5m ...). ts is UTC ISO-8601. Free sources only keep ~30 days of 1m, so this table is
-- the long-term copy: collect regularly or the data is gone.
CREATE TABLE IF NOT EXISTS bars_intraday (
  symbol TEXT NOT NULL, interval TEXT NOT NULL, ts TEXT NOT NULL,
  open REAL, high REAL, low REAL, close REAL, volume REAL,
  PRIMARY KEY (symbol, interval, ts)
);

-- Daily bars and which request windows have been fetched (so a covered window is never re-downloaded).
CREATE TABLE IF NOT EXISTS bars_daily (
  symbol TEXT NOT NULL, adj INTEGER NOT NULL, date TEXT NOT NULL,
  open REAL, high REAL, low REAL, close REAL, volume REAL,
  PRIMARY KEY (symbol, adj, date)
);
CREATE TABLE IF NOT EXISTS bars_daily_cover (
  symbol TEXT NOT NULL, adj INTEGER NOT NULL, start TEXT NOT NULL, end TEXT NOT NULL, fetched_at TEXT NOT NULL,
  PRIMARY KEY (symbol, adj, start, end)
);

-- Archival copies of other free sources (write-through; validation still reads the caches for these).
CREATE TABLE IF NOT EXISTS filings (
  ticker TEXT NOT NULL, filing_date TEXT NOT NULL, form TEXT NOT NULL, item TEXT NOT NULL,
  PRIMARY KEY (ticker, filing_date, form, item)
);
CREATE TABLE IF NOT EXISTS news_daily (
  query TEXT NOT NULL, date TEXT NOT NULL, tone REAL, volume REAL,
  PRIMARY KEY (query, date)
);
CREATE TABLE IF NOT EXISTS macro_series (
  series TEXT NOT NULL, date TEXT NOT NULL, value REAL,
  PRIMARY KEY (series, date)
);

-- FINRA consolidated short interest, twice a month. `settlement` is NOT when it became public: see ingestion/finra.py.
CREATE TABLE IF NOT EXISTS short_interest (
  symbol TEXT NOT NULL, settlement TEXT NOT NULL,
  shares REAL, previous REAL, adv REAL, days_to_cover REAL, change_pct REAL, split INTEGER,
  PRIMARY KEY (symbol, settlement)
);

-- Earnings announcements (yfinance): `at` is the announcement instant in UTC; actual is NULL until reported.
CREATE TABLE IF NOT EXISTS earnings (
  symbol TEXT NOT NULL, at TEXT NOT NULL, eps_estimate REAL, eps_actual REAL, surprise_pct REAL,
  PRIMARY KEY (symbol, at)
);
-- Insider transactions (Nasdaq). `date` is the date Nasdaq lists; treat it as public two business days later.
CREATE TABLE IF NOT EXISTS insider_trades (
  symbol TEXT NOT NULL, date TEXT NOT NULL, insider TEXT NOT NULL, relation TEXT, kind TEXT NOT NULL,
  ownership TEXT, shares REAL NOT NULL, price REAL, held REAL,
  PRIMARY KEY (symbol, date, insider, kind, shares, ownership)
);

# market-ops: rules for agents

Research software for testing whether public information predicts prices. No trading. The vault-root `AGENTS.md` also applies.

## Before using any data

Read [docs/DATA.md](docs/DATA.md) (what each source means and where it misleads), then run:

```bash
.venv/bin/python -m cli.main data-status
```

## Hard rules

- Never run `git add`, `commit`, `push` or `tag`; leave changes in the working tree.
- No secrets, real watchlist names, holdings, account ids or the user's email in tracked files. Private material goes in `private/`.
- Validate before weighting. Fix the sign before the test; never flip a negative result or retune thresholds to pass.
- Use only what was known at the time (`known_at`). `late` and `research` documents never confirm anything.
- Do not work around bot checks, logins or rate limits.

## Before reporting work as done

```bash
.venv/bin/python scripts/check_lines.py
```

```bash
.venv/bin/python -m pytest -q
```

Files stay under 300 lines. New CLI arguments go in `cli/parser.py`, dispatch in `cli/main.py`.

## Where to look next

[HANDOFF.md](HANDOFF.md) (state and traps), [docs/GUIDE.md](docs/GUIDE.md) (commands), [docs/SOURCES.md](docs/SOURCES.md) (sources to add).

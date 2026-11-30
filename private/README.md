# private/

Local-only area. Everything here is gitignored except this file and `.env.example`.
It travels between machines through iCloud, not git.

- `.env` — real secrets (copy from `.env.example`). Load with `set -a; source private/.env; set +a`.
- `cloudflare/` — account ids, API tokens, wrangler overrides.
- `notes/` — personal notes, trading journal, anything not for public view.

Rules: never paste secrets into tracked files, issues or commit messages.
If a secret ever lands in git history, rotate it first, then clean the history.

"""Run manifest: enough to say whether two runs saw the same code, configs and data and got the same numbers."""
from __future__ import annotations

import hashlib
import json
import platform
import subprocess
from importlib import metadata
from pathlib import Path

from storage.base import Store
from weighting.model import config_path

ROOT = Path(__file__).resolve().parent.parent
CONFIGS = ("sources.yaml", "tickers.yaml", "watchlist.yaml", "polymarket.yaml", "fred.yaml", "market_signals.yaml")
# rows before the cutoff, in a fixed order, so later appends do not change the hash
TABLES = {
    "bars_daily": "SELECT symbol,adj,date,open,high,low,close,volume FROM bars_daily WHERE date<? ORDER BY 1,2,3",
    "macro_series": "SELECT series,date,value FROM macro_series WHERE date<? ORDER BY 1,2",
    "pm_prices": "SELECT token,ts,p FROM pm_prices WHERE ts<? ORDER BY 1,2",
    "documents": "SELECT sha256,source,kind,known_at,tickers FROM documents WHERE known_at<? ORDER BY 1",
}


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()[:16]


def data_hashes(store: Store, end: str) -> dict[str, str]:
    out = {}
    for name, query in TABLES.items():
        h = hashlib.sha256()
        for row in store.conn.execute(query, (end,)):
            h.update(repr(row).encode())
        out[name] = h.hexdigest()[:16]
    return out


def code_hash(root: Path = ROOT) -> str:
    """All tracked-style Python and SQL, so uncommitted edits change the hash too."""
    h = hashlib.sha256()
    for p in sorted(root.rglob("*")):
        rel = p.relative_to(root)
        if p.suffix in (".py", ".sql") and not {".venv", "private", "data", "build"} & set(rel.parts):
            h.update(str(rel).encode() + p.read_bytes())
    return h.hexdigest()[:16]


def result_digest(tests: list[dict]) -> str:
    """Numbers only, rounded past floating-point noise, in a fixed order."""
    keys = ("signal", "ticker", "folds", "oos_ic", "t_stat", "fdr_q", "validated")
    norm = lambda v: float(f"{v:.10g}") if isinstance(v, float) else v
    rows = sorted([[norm(r.get(k)) for k in keys] for r in tests], key=lambda r: (str(r[0]), str(r[1])))
    return _sha(json.dumps(rows, sort_keys=True, default=str).encode())


def build(store: Store, start: str, end: str, tests: list[dict]) -> dict:
    def git(*args):
        try:
            return subprocess.check_output(["git", "-C", str(ROOT), *args], text=True, stderr=subprocess.DEVNULL).strip()
        except (OSError, subprocess.CalledProcessError):
            return ""
    versions = {}
    for pkg in ("numpy", "pandas", "pyyaml", "yfinance"):
        try:
            versions[pkg] = metadata.version(pkg)
        except metadata.PackageNotFoundError:
            versions[pkg] = "?"
    configs = {n: _sha(config_path(n).read_bytes()) for n in CONFIGS if config_path(n).exists()}
    return {"start": start, "end": end, "git_commit": git("rev-parse", "HEAD"), "git_dirty": bool(git("status", "--porcelain")),
            "code": code_hash(), "python": platform.python_version(), "packages": versions, "configs": configs,
            "data": data_hashes(store, end), "n_tests": len(tests), "result": result_digest(tests)}


def compare(old: dict, new: dict) -> list[str]:
    """Human-readable differences; an empty list means the run was reproduced."""
    diffs = []
    for key in ("code", "python", "result", "n_tests"):
        if old.get(key) != new.get(key):
            diffs.append(f"{key}: {old.get(key)} -> {new.get(key)}")
    for group in ("configs", "data", "packages"):
        for name in sorted(set(old.get(group, {})) | set(new.get(group, {}))):
            a, b = old.get(group, {}).get(name), new.get(group, {}).get(name)
            if a != b:
                diffs.append(f"{group}.{name}: {a} -> {b}")
    return diffs

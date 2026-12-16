"""Line-count gate from AGENTS.md: <= 200 ideal, 200-300 warn, > 300 fails. Hand-written source only.

Usage: python scripts/check_lines.py [root]   (exit code 1 when any file is over the hard cap)"""
from __future__ import annotations

import sys
from pathlib import Path

WARN, HARD = 200, 300
SOURCE = {".py", ".lean", ".ts", ".tsx", ".js", ".swift", ".go", ".rs", ".java", ".sql"}
SKIP = {".venv", "venv", "node_modules", "vendor", "build", "dist", "lib", "data", "private", ".git",
        "market_ops.egg-info", "__pycache__", ".pytest_cache", ".lake", ".hypothesis"}


def scan(root: Path) -> list[tuple[Path, int]]:
    out = []
    for p in root.rglob("*"):
        if p.suffix in SOURCE and p.is_file() and not (set(p.relative_to(root).parts) & SKIP):
            out.append((p, len(p.read_text(errors="replace").splitlines())))
    return sorted(out, key=lambda x: -x[1])


def main(root: Path | None = None) -> int:
    root = root or Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
    files = scan(root)
    bad = [(p, n) for p, n in files if n > HARD]
    warn = [(p, n) for p, n in files if WARN < n <= HARD]
    for p, n in warn:
        print(f"WARN  {n:4d}  {p.relative_to(root)}  (split soon)")
    for p, n in bad:
        print(f"FAIL  {n:4d}  {p.relative_to(root)}  (over {HARD}: split it)")
    print(f"{len(files)} files checked, {len(warn)} warn, {len(bad)} fail; longest {files[0][1] if files else 0}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

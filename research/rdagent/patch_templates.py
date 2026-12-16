"""Point RD-Agent's factor backtest (hard-coded to Chinese A-shares) at our anonymised US export.

Usage: python patch_templates.py <RD-Agent checkout> <qlib data dir>. Idempotent; fails loudly if a line it
expects is gone (a new RD-Agent version: read the template again)."""
from __future__ import annotations

import re
import sys
from pathlib import Path

EDITS = [(r'provider_uri: ".*?"', 'provider_uri: "{data}"'), (r"region: cn", "region: us"),
         (r"market: &market \S+", "market: &market all"), (r"benchmark: &benchmark \S+", "benchmark: &benchmark BENCH"),
         (r"topk: \d+", "topk: 5"), (r"n_drop: \d+", "n_drop: 1"), (r"limit_threshold: [\d.]+", "limit_threshold: 0.999")]


def patch(repo: Path, data: str) -> list[str]:
    folder = repo / "rdagent" / "scenarios" / "qlib" / "experiment" / "factor_template"
    done = []
    for path in sorted(folder.glob("conf_*.yaml")):
        text = path.read_text()
        for pattern, value in EDITS:
            value = value.format(data=data)
            text, n = re.subn(pattern, value, text)
            if not n and value not in text:
                raise SystemExit(f"{path.name}: nothing matches {pattern!r}; check the RD-Agent version")
        path.write_text(text)
        done.append(path.name)
    if not done:
        raise SystemExit(f"no factor templates under {folder}")
    return done


if __name__ == "__main__":
    print(patch(Path(sys.argv[1]), sys.argv[2]))

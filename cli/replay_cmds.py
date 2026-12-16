"""`market-ops replay MANIFEST`: rerun validate-all from the local database only and check the numbers match."""
from __future__ import annotations

import json
import tempfile
from pathlib import Path

from validation import manifest


def _offline(*_a, **_k):
    raise RuntimeError("replay is offline: the data must already be in the database or its caches")


def replay(path: Path, *, store=None, loader=None, wl=None) -> list[str]:
    from cli.validate_all import validate_all
    from storage import SqliteStore
    from validation.db_data import db_loader

    old = json.loads(path.read_text())
    store = store or SqliteStore(use_vec=False)
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp)
        validate_all(old["start"], old["end"], False, out, store=store, loader=loader or db_loader(store, fetch=_offline),
                     fred_get=_offline, weights_path=out / "weights.yaml", wl=wl)
        new = json.loads((out / f"manifest_{old['start']}_{old['end']}.json").read_text())
    diffs = manifest.compare(old, new)
    print("reproduced: same code, configs, data and results" if not diffs else "NOT reproduced:\n  " + "\n  ".join(diffs))
    return diffs

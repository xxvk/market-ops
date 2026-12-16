"""Runs INSIDE the rdagent4qlib env (imports qlib). A benchmark any proposed factor should beat: LightGBM on
Qlib's Alpha158 features, plus two textbook baselines, with Qlib's own daily rank IC as an independent check of
ours. Target is the next day's close-to-close return, same as our evaluator.

Usage: python qlib_bench.py <qlib data dir> <output dir>"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

LABEL = "Ref($close, -1) / $close - 1"
BASELINES = {"reversal_5": "1 - $close / Ref($close, 5)", "momentum_20": "$close / Ref($close, 20) - 1"}


def main(provider: str, out: Path) -> None:
    os.environ.setdefault("MLFLOW_ALLOW_FILE_STORE", "true")  # qlib records runs as files; newer MLflow refuses
    import pandas as pd
    import qlib
    from qlib.contrib.data.handler import Alpha158
    from qlib.contrib.eva.alpha import calc_ic
    from qlib.contrib.model.gbdt import LGBModel
    from qlib.data import D
    from qlib.data.dataset import DatasetH

    qlib.init(provider_uri=provider, region="us")
    last = D.calendar()[-1]
    handler = Alpha158(instruments="all", start_time="2018-01-01", end_time=last, fit_start_time="2018-01-01",
                       fit_end_time="2022-12-31", label=([LABEL], ["LABEL0"]))
    data = DatasetH(handler, {"train": ("2018-01-01", "2022-12-31"), "valid": ("2023-01-01", "2023-12-31"),
                              "test": ("2024-01-01", last)})
    model = LGBModel(loss="mse", num_leaves=15, max_depth=4, learning_rate=0.05, num_threads=4, seed=7, deterministic=True)
    model.fit(data, verbose_eval=0)
    signals = {"alpha158_lgbm": model.predict(data, segment="test")}
    raw = D.features(D.instruments("all"), [LABEL, *BASELINES.values()], start_time="2024-01-01", end_time=last)
    raw.columns = ["label", *BASELINES]
    raw = raw.swaplevel().sort_index()
    signals.update({name: raw[name] for name in BASELINES})

    out.mkdir(parents=True, exist_ok=True)
    ics = {}
    for name, values in signals.items():
        values = values.sort_index()
        values.index.names = ["datetime", "instrument"]
        values.to_frame("f").to_hdf(out / f"{name}.h5", key="data")
        joined = pd.concat({"p": values, "r": raw["label"]}, axis=1).dropna()
        ics[name] = float(calc_ic(joined["p"], joined["r"])[1].mean())  # [1] = daily Spearman
    (out / "qlib_ic.json").write_text(json.dumps(ics, indent=2))
    print(json.dumps(ics))


if __name__ == "__main__":
    main(sys.argv[1], Path(sys.argv[2]))

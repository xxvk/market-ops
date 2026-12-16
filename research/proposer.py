"""Asks DeepSeek for one factor at a time. It is told the data layout and the development scores so far:
never a symbol name, never anything from the confirmation window."""
from __future__ import annotations

import json
import os

URL = "https://api.deepseek.com/chat/completions"
SYSTEM = """You propose ONE daily cross-sectional stock factor per reply, as JSON with keys
"name", "hypothesis" (one sentence, economic reason), "direction" (1 if a higher value should predict a higher
next-day return, -1 if lower; decide before seeing any result), "code".
"code" is a complete Python script (pandas, numpy only) that reads ./daily_pv.h5 with key "data" (index:
datetime, instrument; columns $open $close $high $low $volume $factor) and writes a one-column DataFrame with
the same index to ./result.h5 with key "data". Use only past and same-day values: the script is re-run with later
data removed and rejected if earlier values change. No network or file access besides these two files.
Do not repeat an earlier idea or merely flip its sign. Daily US stocks; the script must finish within a few minutes."""


def parse(reply: str) -> dict:
    idea = json.loads(reply)
    if not {"name", "direction", "code"} <= set(idea) or int(idea["direction"]) not in (-1, 1):
        raise ValueError("reply lacks name, code or a direction of +1/-1")
    return idea


def prompt(history: list[dict]) -> str:
    seen = [{"name": h["name"], "hypothesis": h["hypothesis"], "direction": h["direction"],
             "dev_rank_ic": h["dev"].get("oos_ic"), "dev_t": h["dev"].get("t_stat"),
             "problem": h["dev"].get("error", "")[-200:] or ("looked ahead" if "lookahead_values" in h["dev"] else "")}
            for h in history[-20:]]
    return "Results so far on the development period (2018-2023):\n" + json.dumps(seen, default=str) + "\nPropose the next one."


def deepseek(history: list[dict]) -> dict:
    import requests

    r = requests.post(URL, timeout=600, headers={"Authorization": f"Bearer {os.environ['DEEPSEEK_API_KEY']}"},
                      json={"model": "deepseek-flash", "response_format": {"type": "json_object"},
                            "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt(history)}]})
    r.raise_for_status()
    return parse(r.json()["choices"][0]["message"]["content"])

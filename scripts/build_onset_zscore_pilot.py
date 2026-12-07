"""Build exploratory fixed-case screens from onset-day z-scores."""
import json
import math
from datetime import timedelta
from pathlib import Path

import numpy as np
import polars as pl

from narrative.config import load_definitions
from narrative.pilot import bars_by_coin
from narrative.prices import median_quote_volume

root = Path("data/raw/pilot_recovery")
cases = [
    ("events_fixed.parquet", "restaking-2024-03:108"),
    ("events_fixed_reviewed.parquet", "ai-agents-2024-11:142"),
]
rules = load_definitions()["event"]
records, audit = [], []
for filename, event_id in cases:
    event = next(e for e in pl.read_parquet(root / filename).to_dicts() if e["event_id"] == event_id)
    bars = bars_by_coin(event["td"], bars_path=root / "binance_usdt_1d.parquet", symbol_map=root / "symbol_map.json")
    scores = []
    onset_moves = {}
    for coin in event["coin_ids"]:
        start = event["t0"] - timedelta(days=22)
        prices = bars.filter((pl.col("symbol") == coin) & pl.col("session_date").is_between(start, event["t0"])).sort("session_date")
        dates, closes = prices["session_date"].to_list(), prices["close"].to_list()
        if len(dates) != 23 or any(d != start + timedelta(days=i) for i, d in enumerate(dates)) or any(c is None or c <= 0 for c in closes):
            audit.append({"event_id": event_id, "coin": coin, "excluded": "missing 23 consecutive valid closes"})
            continue
        returns = np.diff(np.log(closes))
        sd = float(np.std(returns[:21], ddof=0))
        if not math.isfinite(sd) or sd == 0:
            audit.append({"event_id": event_id, "coin": coin, "excluded": "zero or invalid baseline volatility"})
            continue
        score = float((returns[21] - np.mean(returns[:21])) / sd)
        onset_moves[coin] = float(returns[21])
        scores.append((coin, score))
    leaders = [coin for coin, score in sorted(scores, key=lambda x: (-x[1], x[0])) if score > 0 and onset_moves[coin] > 0][:rules["leader_count"]]
    median = float(np.median([score for _, score in scores])) if scores else None
    laggards = []
    for coin, score in sorted(scores, key=lambda x: (-x[1], x[0])):
        volume = median_quote_volume(bars, coin, event["td"])
        eligible = coin not in leaders and score < median and volume is not None and volume >= rules["min_median_quote_volume_usd"]
        if eligible:
            laggards.append(coin)
        audit.append({"event_id": event_id, "coin": coin, "onset_log_return": onset_moves[coin], "z_score": score, "median_z": median, "leader": coin in leaders, "laggard": eligible, "median_quote_volume": volume})
    event.update(leaders=leaders, laggards=laggards, definitions_sha256="exploratory+cased+fixed-case+onset-z21-log-population-v1")
    records.append(event)
    print(event_id, "leaders", leaders, "laggards", laggards, flush=True)
pl.from_dicts(records, schema_overrides={c: pl.List(pl.String) for c in ("leaders", "laggards", "coin_ids", "ticker_only")}).write_parquet(root / "events_fixed_onset_z21.parquet")
(root / "onset_z21_audit.json").write_text(json.dumps(audit, indent=2))

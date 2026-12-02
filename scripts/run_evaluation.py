"""Forward returns for accepted events only.

python scripts/run_evaluation.py --tag llama31-8b

An event counts as accepted when configs/pilot_events.yaml lists it under `events` with `accepted: true` and at least
two names in `accepted_by`. Anything else is skipped, so nobody sees a forward return before the review.
"""
import argparse
import json
from datetime import date

import numpy as np
import polars as pl

from narrative.backtest import bootstrap_mean, excess_vs_random
from narrative.config import PACKAGE_ROOT, load_definitions, load_yaml
from narrative.pilot import OUT, bars_by_coin

ap = argparse.ArgumentParser()
ap.add_argument("--tag", required=True)
args = ap.parse_args()
frozen = load_definitions()
listed = load_yaml(PACKAGE_ROOT / "configs" / "pilot_events.yaml").get("events") or []
accepted = {e["id"] for e in listed if e.get("accepted") is True and len(set(e.get("accepted_by") or [])) >= 2}
if not accepted:
    raise SystemExit("No accepted events in configs/pilot_events.yaml. Review data/processed/pilot/review_sheet.md first.")
events = {e["event_id"]: e for e in pl.read_parquet(OUT / "events.parquet").iter_rows(named=True)}
ranking = json.loads((OUT / f"ranking_{args.tag}.json").read_text())
ex, bars, rows = frozen["execution"], bars_by_coin(date(2026, 9, 30)), []
for item in ranking["events"]:
    if item["event_id"] not in accepted:
        continue
    event = events[item["event_id"]]
    picks = [p["coin_id"] for p in sorted(item["picks"], key=lambda p: p["rank"]) if p["coin_id"] in event["laggards"]]
    for h in ex["reported_horizons_days"]:
        row = {"event_id": item["event_id"], "horizon": h, "status": item["status"], "n_picks": len(picks[: ex["top_k"]])}
        # The random book has as many names as the model named, so a short list is compared with a short list.
        k = min(ex["top_k"], len(picks))
        res = excess_vs_random(bars, picks, event["laggards"], event["td"], h, k, ex["random_baseline_draws"],
                               ex["cost_bps_round_trip"], np.random.default_rng(0)) if k else None
        rows.append({**row, **(res or {"book": None, "random_baseline": None, "excess": None})})
table = pl.DataFrame(rows)
table.write_csv(OUT / f"evaluation_{args.tag}.csv")
for h in ex["reported_horizons_days"]:
    values = table.filter((pl.col("horizon") == h) & pl.col("excess").is_not_null())["excess"].to_list()
    print(h, "days:", bootstrap_mean(values, 2000, np.random.default_rng(0), frozen["significance"]["min_events_for_claim"]))
print("unranked events (abstained or failed):", sum(1 for i in ranking["events"] if i["event_id"] in accepted and not i["picks"]))

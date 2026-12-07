"""Forward returns for accepted events only.

python scripts/run_evaluation.py --tag llama31-8b

An event counts as accepted when configs/pilot_events.yaml lists it under `events` with `accepted: true` and at least
two names in `accepted_by`. Anything else is skipped, so nobody sees a forward return before the review.
"""
import argparse
import json
from collections import Counter
from datetime import date
from pathlib import Path

import numpy as np
import polars as pl

from narrative.backtest import bootstrap_mean
from narrative.config import PACKAGE_ROOT, load_definitions, load_yaml
from narrative.pilot import OUT, bars_by_coin, evaluate

ap = argparse.ArgumentParser()
ap.add_argument("--data-dir", type=Path, help="directory with rebuilt events, prices, symbol mappings and rankings")
ap.add_argument("--tag", required=True)
ap.add_argument("--events-tag", default="", help="read events<tag>.parquet, e.g. _variant")
args = ap.parse_args()
frozen = load_definitions()
listed = load_yaml(PACKAGE_ROOT / "configs" / "pilot_events.yaml").get("events") or []
accepted = {e["id"] for e in listed if e.get("accepted") is True and len(set(e.get("accepted_by") or [])) >= 2}
if not accepted:
    raise SystemExit("No accepted events in configs/pilot_events.yaml. Review data/processed/pilot/review_sheet.md first.")
out_dir = args.data_dir or OUT
events = {e["event_id"]: e for e in pl.read_parquet(out_dir / f"events{args.events_tag}.parquet").iter_rows(named=True)}
ranking = json.loads((out_dir / f"ranking_{args.tag}.json").read_text())
sha = next(iter(events.values()))["definitions_sha256"]
if ranking["definitions_sha256"] != sha:
    raise SystemExit(f"The ranking was built from {ranking['definitions_sha256']}, the events from {sha}. Use the same events file.")
if ranking.get("events_file") != f"events{args.events_tag}.parquet":
    raise SystemExit("Ranking and evaluation must use the same events file.")
if not any(item["event_id"] in accepted and item["event_id"] in events for item in ranking["events"]):
    raise SystemExit("No accepted events in this ranking and events file.")
bars = bars_by_coin(
    date(2026, 9, 30),
    bars_path=args.data_dir / "binance_usdt_1d.parquet" if args.data_dir else None,
    symbol_map=args.data_dir / "symbol_map.json" if args.data_dir else None,
)
table = evaluate(events, ranking, accepted, bars, frozen)
table = table.with_columns(pl.lit(sha).alias("definitions_sha256"))
table.write_csv(out_dir / f"evaluation_{args.tag}.csv")
for h in frozen["execution"]["reported_horizons_days"]:
    horizon = table.filter(pl.col("horizon") == h)
    values = horizon["excess"].drop_nulls().to_list()
    print(h, "days, excess vs random:", bootstrap_mean(values, 2000, np.random.default_rng(0), frozen["significance"]["min_events_for_claim"]))
    vs_leaders = horizon.drop_nulls(["book", "leaders_book"])
    print(h, "days, book minus leaders:", bootstrap_mean((vs_leaders["book"] - vs_leaders["leaders_book"]).to_list(), 2000,
          np.random.default_rng(0), frozen["significance"]["min_events_for_claim"]))
    for metric in ("hit_rate", "rank_correlation"):
        measured = horizon[metric].drop_nulls()
        print(h, f"days, mean {metric}:", measured.mean(), f"({len(measured)} events)")
statuses = Counter(item["status"] for item in ranking["events"] if item["event_id"] in accepted)
print("Accepted event ranking statuses:", dict(sorted(statuses.items())))

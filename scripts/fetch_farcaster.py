"""python scripts/fetch_farcaster.py --window restaking-2024-03 --window ai-agents-2024-11

One pass over the public casts dump for all the windows given, so name every window in one run.
Reads about 12.6 GB. A rerun skips finished row groups; adding a window later needs a fresh --out.
"""
import argparse
from datetime import date
from pathlib import Path

from narrative.config import PACKAGE_ROOT, load_yaml
from narrative.sources.common import append_log
from narrative.sources.farcaster import collect

ap = argparse.ArgumentParser()
ap.add_argument("--window", action="append", required=True)
ap.add_argument("--out", type=Path, default=PACKAGE_ROOT / "data" / "raw" / "farcaster")
ap.add_argument("--budget-gb", type=float, default=14.0)
args = ap.parse_args()
windows = {w["id"]: w for w in load_yaml(PACKAGE_ROOT / "configs" / "sources.yaml")["windows"]}
spans = [(date.fromisoformat(windows[w]["start"]), date.fromisoformat(windows[w]["end"])) for w in args.window]
log_path = PACKAGE_ROOT / "data" / "processed" / "fetch_log_sources.jsonl"
collect(spans, args.out, lambda row: (append_log(log_path, [row]), print(row, flush=True)), budget_gb=args.budget_gb)

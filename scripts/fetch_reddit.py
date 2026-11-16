"""python scripts/fetch_reddit.py --window restaking-2024-03 [--out data/raw/reddit]"""
import argparse
from datetime import date
from pathlib import Path

from narrative.config import PACKAGE_ROOT, load_yaml
from narrative.sources.common import append_log
from narrative.sources.reddit import fetch_range

ap = argparse.ArgumentParser()
ap.add_argument("--window", action="append", required=True)
ap.add_argument("--out", type=Path, default=PACKAGE_ROOT / "data" / "raw" / "reddit")
ap.add_argument("--subreddit", action="append", help="override the configured list")
args = ap.parse_args()
cfg = load_yaml(PACKAGE_ROOT / "configs" / "sources.yaml")
windows = {w["id"]: w for w in cfg["windows"]}
log_path = PACKAGE_ROOT / "data" / "processed" / "fetch_log_sources.jsonl"
subs = args.subreddit or cfg["reddit"]["subreddits"]
for wid in args.window:
    w = windows[wid]
    fetch_range(subs, date.fromisoformat(w["start"]), date.fromisoformat(w["end"]), args.out,
                lambda row: (append_log(log_path, [row]), print(row, flush=True)))

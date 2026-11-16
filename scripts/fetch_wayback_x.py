"""python scripts/fetch_wayback_x.py --window ai-agents-2024-11

Archived tweets of the accounts listed under wayback_x.accounts in configs/sources.yaml.
About one request per tweet to web.archive.org, one second apart.
"""
import argparse
from datetime import date
from pathlib import Path

from narrative.config import PACKAGE_ROOT, load_yaml
from narrative.sources.common import append_log
from narrative.sources.wayback_x import collect

ap = argparse.ArgumentParser()
ap.add_argument("--window", action="append", required=True)
ap.add_argument("--account", action="append", help="default: wayback_x.accounts in configs/sources.yaml")
ap.add_argument("--out", type=Path, default=PACKAGE_ROOT / "data" / "raw" / "wayback_x")
ap.add_argument("--max-tweets", type=int, default=3000, help="per account")
args = ap.parse_args()
cfg = load_yaml(PACKAGE_ROOT / "configs" / "sources.yaml")
windows = {w["id"]: w for w in cfg["windows"]}
spans = [(date.fromisoformat(windows[w]["start"]), date.fromisoformat(windows[w]["end"])) for w in args.window]
log_path = PACKAGE_ROOT / "data" / "processed" / "fetch_log_sources.jsonl"
collect(args.account or cfg["wayback_x"]["accounts"], spans, args.out,
        lambda row: (append_log(log_path, [row]), print(row, flush=True)), max_tweets=args.max_tweets)

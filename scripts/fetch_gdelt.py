"""python scripts/fetch_gdelt.py --window restaking-2024-03"""
import argparse
from datetime import date
from pathlib import Path

from narrative.config import PACKAGE_ROOT, load_yaml
from narrative.sources.common import append_log
from narrative.sources.gdelt import fetch_range

ap = argparse.ArgumentParser()
ap.add_argument("--window", action="append", required=True)
ap.add_argument("--out", type=Path, default=PACKAGE_ROOT / "data" / "raw" / "gdelt")
args = ap.parse_args()
windows = {w["id"]: w for w in load_yaml(PACKAGE_ROOT / "configs" / "sources.yaml")["windows"]}
log_path = PACKAGE_ROOT / "data" / "processed" / "fetch_log_sources.jsonl"
for wid in args.window:
    w = windows[wid]
    fetch_range(date.fromisoformat(w["start"]), date.fromisoformat(w["end"]), args.out,
                lambda row: (append_log(log_path, [row]), print(row, flush=True)))

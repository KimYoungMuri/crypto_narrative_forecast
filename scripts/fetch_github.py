"""Release notes for every symbol that was in the volume top-200 on any date in the given windows."""
import argparse
from datetime import date
from pathlib import Path

import polars as pl

from narrative.config import PACKAGE_ROOT, load_yaml
from narrative.sources.common import append_log
from narrative.sources.github_releases import collect

ap = argparse.ArgumentParser()
ap.add_argument("--window", action="append", required=True)
ap.add_argument("--extra-symbol", action="append", default=[], help="narrative tokens outside the universe, e.g. VIRTUALUSDT")
args = ap.parse_args()
cfg = load_yaml(PACKAGE_ROOT / "configs" / "sources.yaml")
windows = {w["id"]: w for w in cfg["windows"]}
uni = pl.read_parquet(PACKAGE_ROOT / "data" / "processed" / "universe_volume_top200.parquet")
symbols = set(args.extra_symbol)
for wid in args.window:
    w = windows[wid]
    sub = uni.filter((pl.col("as_of") >= date.fromisoformat(w["start"])) & (pl.col("as_of") <= date.fromisoformat(w["end"])))
    symbols |= set(sub["symbol"].to_list())
log_path = PACKAGE_ROOT / "data" / "processed" / "fetch_log_sources.jsonl"
print("symbols", len(symbols), flush=True)
frame = collect(sorted(symbols), PACKAGE_ROOT / "data" / "raw" / "github", lambda r: (append_log(log_path, [r]), print(r, flush=True)),
                overrides=cfg.get("github", {}).get("overrides"), coin_ids=cfg.get("github", {}).get("coin_ids"))
print("release rows this run", frame.height)

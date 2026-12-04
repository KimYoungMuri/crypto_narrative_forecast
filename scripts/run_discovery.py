"""Stage 1 on the full corpus. Writes events.parquet and a review sheet with no returns after the decision date.

python scripts/run_discovery.py --window restaking-2024-03 --window ai-agents-2024-11
"""
import argparse
import time
from collections import Counter
from datetime import datetime, timezone

import polars as pl

from narrative.config import definitions_hash, load_definitions
from narrative.pilot import OUT, STOP, WORD, candidate_sets, discover_window, top_terms

ap = argparse.ArgumentParser()
ap.add_argument("--window", action="append", required=True)
ap.add_argument("--deny", default="", help="extra ambiguous tickers, comma separated: a proposed change, not the frozen rule")
ap.add_argument("--cased", action="store_true", help="proposed: symbols count only in capitals or after a $")
ap.add_argument("--first-qualifying", action="store_true", help="proposed: onset is the first spike day with enough linked tokens")
ap.add_argument("--out-tag", default="", help="suffix for the output files; required with --deny")
args = ap.parse_args()
if (args.deny or args.cased or args.first_qualifying) and not args.out_tag:
    ap.error("--deny, --cased and --first-qualifying change the frozen rule, so give an --out-tag")
frozen, sha = load_definitions(), definitions_hash()
frozen["ambiguous_symbols"] = frozen["ambiguous_symbols"] + [s for s in args.deny.split(",") if s]
if args.deny:
    sha += "+deny:" + args.deny
frozen["variant"] = {"cased_symbols": args.cased, "onset": "first_qualifying" if args.first_qualifying else "first_spike"}
sha += "+cased" * args.cased + "+first_qualifying" * args.first_qualifying
OUT.mkdir(parents=True, exist_ok=True)
rows, sheet = [], [
    "# Event review sheet", "",
    f"Definitions {sha}. Built {datetime.now(timezone.utc):%Y-%m-%d} from text dated on or before each decision date.",
    "Nothing here uses a price after the decision date. Two reviewers mark each event in `configs/pilot_events.yaml` before anyone computes returns.", "",
]
for window in args.window:
    t = time.time()
    events, posts, _ = discover_window(window, frozen)
    background: Counter = Counter()
    for text in posts["text"].to_list():
        background.update(set(WORD.findall(text.lower())) - STOP)
    print(window, posts.height, "docs,", posts["cluster_id"].n_unique(), "clusters,", events.height, "events,", f"{time.time()-t:.0f}s", flush=True)
    for event in events.sort("t0", "cluster_id").iter_rows(named=True):
        members = posts.filter((pl.col("cluster_id") == event["cluster_id"]) & (pl.col("timestamp").dt.date() <= event["td"]))
        onset = members.filter(pl.col("timestamp").dt.date() == event["t0"])
        terms = top_terms(members["text"].to_list(), background, posts.height)
        sets = candidate_sets(event, frozen)
        eid = f"{window}:{event['cluster_id']}"
        rows.append({"event_id": eid, "window": window, **event, "terms": terms, "onset_sources": onset["source"].n_unique(),
                     "onset_unique_texts": onset["text"].n_unique(), "leaders": sets["leaders"], "laggards": sets["laggards"], "definitions_sha256": sha})
        sheet += [f"## {eid}", "", f"- t0 {event['t0']}, decision {event['td']}, {event['spike_count']} posts on t0, {members.height} posts by the decision date",
                  f"- sources on t0: {dict(Counter(onset['source'].to_list()))}", f"- terms: {', '.join(terms)}",
                  f"- linked tokens ({len(event['coin_ids'])}): {', '.join(event['coin_ids'][:25])}",
                  f"- leaders: {', '.join(sets['leaders']) or 'none'}", f"- laggards ({len(sets['laggards'])}): {', '.join(sets['laggards'][:20]) or 'none'}", "- sample posts on t0:"]
        sheet += [f"    - [{s}] {x[:110]}" for s, x in onset.select("source", pl.col("text").str.replace_all(r"\s+", " ")).head(8).iter_rows()] + [""]
pl.DataFrame(rows).write_parquet(OUT / f"events{args.out_tag}.parquet")
(OUT / f"review_sheet{args.out_tag}.md").write_text("\n".join(sheet))
print(len(rows), "events written")

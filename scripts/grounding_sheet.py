"""python scripts/grounding_sheet.py --tag llama31-8b_variant --events-tag _variant

One row per pick and citation, for hand labels of the grounding rate. The automatic check only asks whether the quote
is a real span that names the asset; a reader decides whether it supports the pick as a laggard of this narrative.
Labels: supported | not_supporting | stale | contradicts_role | wrong_link. Reads no return.
"""
import argparse
import json

import polars as pl

from narrative.pilot import CORPUS, OUT

ap = argparse.ArgumentParser()
ap.add_argument("--tag", required=True)
ap.add_argument("--events-tag", default="")
args = ap.parse_args()
ranking = json.loads((OUT / f"ranking_{args.tag}.json").read_text())
events = {e["event_id"]: e for e in pl.read_parquet(OUT / f"events{args.events_tag}.parquet").iter_rows(named=True)}
posts = pl.concat([pl.read_parquet(CORPUS / f"posts_{w}.parquet").select("post_id", "published_at", "source")
                   for w in {e["window"] for e in events.values()}]).unique("post_id")
dated = {r["post_id"]: r for r in posts.iter_rows(named=True)}
rows = []
for item in ranking["events"]:
    if item["status"] == "too_few_laggards":
        continue
    event = events[item["event_id"]]
    for pick in item["picks"] or [{"asset_alias": "", "rank": None, "reason": item.get("error") or item.get("abstain_reason") or "", "citations": [{}]}]:
        for cite in pick["citations"] or [{}]:
            doc = dated.get(cite.get("chunk_id"), {})
            at = doc.get("published_at")
            rows.append({"event_id": item["event_id"], "status": item["status"], "t0": event["t0"], "decision": event["td"],
                         "terms": ", ".join(event["terms"][:6]), "asset": pick["asset_alias"], "rank": pick["rank"],
                         "reason": pick["reason"], "chunk_id": cite.get("chunk_id"), "source": doc.get("source"),
                         "quote_date": at.date() if at else None, "days_before_onset": (event["t0"] - at.date()).days if at else None,
                         "quote": cite.get("quote"), "first_read": "", "second_read": ""})
table = pl.DataFrame(rows)
table.write_csv(OUT / f"grounding_{args.tag}.csv")
print(table.height, "rows,", table.filter(pl.col("days_before_onset") > 14).height, "quotes dated more than 14 days before the onset")

"""Run a slice of the collected corpus through the project's own discovery and retrieval code.

This is a plumbing check: do the documents, the universe and the aliases fit
narrative.discover.discover_events and narrative.retrieve.retrieve with the frozen settings?
It is not the pilot review. The slice is cut by subreddit and by a fixed stride, never by theme.
"""
import argparse
import json
import time
from datetime import date, datetime, timezone

import numpy as np
import polars as pl

from narrative.config import PACKAGE_ROOT, load_yaml
from narrative.discover import discover_events
from narrative.retrieve import retrieve
from narrative.sources.adapter import aliases_as_of, to_posts

ap = argparse.ArgumentParser()
ap.add_argument("--start", default="2024-01-31")
ap.add_argument("--as-of", default="2024-04-03")
ap.add_argument("--subreddit", action="append", default=None)
ap.add_argument("--gdelt-stride", type=int, default=10, help="keep every Nth GDELT row in time order")
ap.add_argument("--query", default="liquid restaking points")
args = ap.parse_args()

frozen = load_yaml(PACKAGE_ROOT / "configs" / "frozen_definitions.yaml")
start = datetime.fromisoformat(args.start).replace(tzinfo=timezone.utc)
as_of = datetime.fromisoformat(args.as_of + "T23:59:59").replace(tzinfo=timezone.utc)
subs = args.subreddit or ["ethfinance", "ethstaker", "defi", "CryptoTechnology", "ethereum", "altcoin", "SatoshiStreetBets"]

docs = pl.read_parquet(PACKAGE_ROOT / "data" / "processed" / "corpus" / "docs.parquet")
docs = docs.filter((pl.col("published_at") >= start) & (pl.col("published_at") <= as_of))
gdelt = docs.filter(pl.col("source") == "gdelt").sort("published_at", "doc_id").gather_every(args.gdelt_stride)
part = pl.concat([docs.filter((pl.col("source") == "reddit") & pl.col("subsource").is_in(subs)), docs.filter(pl.col("source") == "github"), gdelt])
posts = to_posts(part)
print("slice", posts.group_by("source").len().sort("source").to_dicts(), flush=True)

aliases = aliases_as_of(date.fromisoformat(args.as_of))
print("aliases (universe on the as-of date with a known coin)", aliases.height, flush=True)

from sentence_transformers import SentenceTransformer

model = SentenceTransformer(frozen["embedder"]["production"])
t = time.time()
vectors = model.encode(posts["text"].to_list(), batch_size=128, normalize_embeddings=True, show_progress_bar=False)
print(f"embedded {len(vectors)} in {time.time() - t:.0f}s, dim {vectors.shape[1]}", flush=True)

ev = frozen["event"]
t = time.time()
events = discover_events(
    posts, vectors, aliases, as_of, frozen["ambiguous_symbols"],
    spike_sigma=ev["spike_sigma"], spike_lookback_days=ev["spike_lookback_days"], min_linked_tokens=ev["min_linked_tokens"],
    decision_lag_days=ev["decision_lag_days"], cluster_cosine_threshold=ev["cluster_cosine_threshold"],
)
print(f"discover_events: {events.height} events in {time.time() - t:.0f}s", flush=True)
print(events.sort("n_docs", descending=True).head(15))

decision = date.fromisoformat("2024-03-15")
chunks = posts.rename({"post_id": "chunk_id"})
found = retrieve(chunks, np.asarray(vectors), args.query, model.encode([args.query], normalize_embeddings=True)[0], decision,
                 top_k=frozen["retrieval"]["top_k_passages"], rrf_c=frozen["retrieval"]["rrf_c"])
latest = found["published_at"].max()
assert latest.date() <= decision, "retrieval returned a passage from after the decision"
print(f"retrieve('{args.query}', decision {decision}): {found.height} passages, latest {latest}")
for row in found.iter_rows(named=True):
    print("  ", row["published_at"].date(), row["source"], row["text"][:90].replace("\n", " "))
out = PACKAGE_ROOT / "data" / "processed" / "corpus" / "pipeline_check.json"
out.write_text(json.dumps({"slice": posts.group_by("source").len().to_dicts(), "aliases": aliases.height, "events": events.height,
                           "as_of": args.as_of, "events_table": events.to_dicts()}, default=str, indent=1))

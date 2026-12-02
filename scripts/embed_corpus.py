"""Embed the cleaned corpus inside the pilot windows with the frozen embedder, once, and cache it.

Writes data/processed/corpus/emb_<window>.npy (float32) and posts_<window>.parquet in the same row order.
"""
import argparse
from datetime import date, datetime, timedelta, timezone

import numpy as np
import polars as pl

from narrative.config import PACKAGE_ROOT, load_yaml
from narrative.sources.adapter import to_posts
from narrative.sources.common import utc

ap = argparse.ArgumentParser()
ap.add_argument("--window", action="append", required=True)
args = ap.parse_args()
from sentence_transformers import SentenceTransformer

frozen = load_yaml(PACKAGE_ROOT / "configs" / "frozen_definitions.yaml")
model = SentenceTransformer(frozen["embedder"]["production"])
windows = {w["id"]: w for w in load_yaml(PACKAGE_ROOT / "configs" / "sources.yaml")["windows"]}
out = PACKAGE_ROOT / "data" / "processed" / "corpus"
docs = pl.read_parquet(out / "docs.parquet")
for wid in args.window:
    a, b = date.fromisoformat(windows[wid]["start"]), date.fromisoformat(windows[wid]["end"])
    posts = to_posts(docs.filter((pl.col("published_at") >= utc(a)) & (pl.col("published_at") < utc(b + timedelta(days=1)))))
    vectors = model.encode(posts["text"].to_list(), batch_size=256, normalize_embeddings=True, show_progress_bar=False)
    np.save(out / f"emb_{wid}.npy", vectors.astype(np.float32))
    posts.write_parquet(out / f"posts_{wid}.parquet")
    print(wid, vectors.shape, posts.group_by("source").len().to_dicts(), flush=True)

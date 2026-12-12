"""Stage 3 on the discovered events, with any OpenAI-compatible server (vLLM, or Ollama at http://127.0.0.1:11434/v1).

python scripts/run_ranking.py --model llama3.1:8b-instruct-fp16 --tag llama31-8b

Reads events.parquet and text dated on or before each decision date. Reads no forward return.
Choices made here that the frozen config leaves open (recorded in the output):
- Evidence: the top 8 passages (frozen top_k and RRF) per laggard, from documents in the window that link to it.
- A passage is cut to 400 characters. Passages are added in rounds, one per laggard, until the character budget is used.
- Laggards are named by ticker, so a citation can name the asset. Returns are not shown.
"""
import argparse
import json
import time
from datetime import timedelta
from pathlib import Path

import numpy as np
import polars as pl

from narrative.config import load_definitions
from narrative.link_tickers import link_posts
from narrative.pilot import CORPUS, OUT
from narrative.rank import OpenAICompatibleClient, build_rank_prompt, rank_candidates
from narrative.retrieve import retrieve
from narrative.sources.adapter import aliases_as_of

ap = argparse.ArgumentParser()
ap.add_argument("--event", action="append", help="rank only the supplied event ID, repeatable")
ap.add_argument("--data-dir", type=Path, help="directory with rebuilt events, corpus, universe and symbol map")
ap.add_argument("--output-dir", type=Path, help="write ranking files here instead of the input directory")
ap.add_argument("--compare-to", type=Path, help="report whether each rerun matches a saved status and ordered token list")
ap.add_argument("--model", required=True)
ap.add_argument("--tag", required=True)
ap.add_argument("--base-url", default="http://127.0.0.1:11434/v1")
ap.add_argument("--budget-chars", type=int, default=24000)
ap.add_argument("--max-laggards", type=int, default=40)
ap.add_argument("--save-inputs", type=Path, help="save initial ranking prompts and evidence for reproducibility")
ap.add_argument("--prepare-only", action="store_true", help="save prompts without calling the model (requires --save-inputs)")
ap.add_argument("--events-tag", default="", help="read events<tag>.parquet, e.g. _variant")
ap.add_argument("--since-days", type=int, default=None,
                help="ablation: evidence only from onset minus this many days up to the decision date (default: the whole window)")
args = ap.parse_args()
if args.prepare_only and not args.save_inputs:
    ap.error("--prepare-only requires --save-inputs")
frozen = load_definitions()
data_dir = args.data_dir or OUT
out_dir = args.output_dir or data_dir
corpus_dir = args.data_dir / ("fixed_corpus" if args.events_tag.startswith("_fixed") else "corpus") if args.data_dir else CORPUS
universe = args.data_dir / "universe_volume_top200.parquet" if args.data_dir else None
symbol_map = args.data_dir / "symbol_map.json" if args.data_dir else None
events = pl.read_parquet(data_dir / f"events{args.events_tag}.parquet")
if args.event:
    events = events.filter(pl.col("event_id").is_in(args.event))
    missing = set(args.event) - set(events["event_id"])
    if missing:
        ap.error(f"unknown event IDs: {', '.join(sorted(missing))}")
if events.is_empty():
    ap.error("no events to rank")
reference = {}
if args.compare_to:
    if args.prepare_only:
        ap.error("--compare-to requires a ranking run")
    if any(args.compare_to.resolve() == (out_dir / filename).resolve()
           for filename in (f"ranking_{args.tag}.json", f"ranking_{args.tag}.partial.json")):
        ap.error("--compare-to must be separate from the ranking output")
    saved_run = json.loads(args.compare_to.read_text(encoding="utf-8"))
    if (saved_run["events_file"] != f"events{args.events_tag}.parquet"
            or saved_run["definitions_sha256"] != events["definitions_sha256"][0]):
        ap.error("--compare-to must use the same event table and screen")
    reference = {event["event_id"]: event for event in saved_run["events"]}
    missing = set(events["event_id"]) - reference.keys()
    if missing:
        ap.error(f"--compare-to is missing event IDs: {', '.join(sorted(missing))}")
if not args.prepare_only:
    out_dir.mkdir(parents=True, exist_ok=True)
cased = "+cased" in events["definitions_sha256"][0]  # link evidence with the rule that found the events
client = OpenAICompatibleClient(args.model, base_url=args.base_url, api_key="none", timeout=900)
from sentence_transformers import SentenceTransformer

encoder = SentenceTransformer(frozen["embedder"]["production"])
top_k, rrf_c = frozen["retrieval"]["top_k_passages"], frozen["retrieval"]["rrf_c"]
results = []
for window in events["window"].unique(maintain_order=True).to_list():
    posts = pl.read_parquet(corpus_dir / f"posts_{window}.parquet").rename({"post_id": "chunk_id"})
    vectors = np.load(corpus_dir / f"emb_{window}.npy")
    if len(vectors) != posts.height:
        raise SystemExit(f"{window}: posts and embeddings have different row counts")
    for event in events.filter(pl.col("window") == window).iter_rows(named=True):
        laggards = event["laggards"][: args.max_laggards]
        if len(laggards) < (2 if "+fixed-case" in event["definitions_sha256"] else frozen["execution"]["top_k"] + 1):
            results.append({"event_id": event["event_id"], "status": "too_few_laggards", "n_laggards": len(laggards), "picks": []})
            continue
        table = aliases_as_of(event["td"], universe, symbol_map).filter(pl.col("coin_id").is_in(laggards))
        if event.get("ticker_only"):
            table = table.with_columns(
                pl.when(pl.col("coin_id").is_in(event["ticker_only"])).then(pl.lit("")).otherwise(pl.col("name")).alias("name")
            )
        names = {r["coin_id"]: (r["symbol"], r["name"]) for r in table.iter_rows(named=True)}
        seen = (posts["published_at"].dt.date() <= event["td"]).to_numpy()
        if args.since_days is not None:
            seen &= (posts["published_at"].dt.date() >= event["t0"] - timedelta(days=args.since_days)).to_numpy()
        if event.get("anchor"):
            seen &= posts["text"].str.contains(event["anchor"]).to_numpy()
        visible = posts.filter(pl.Series(seen))
        linked = link_posts(visible, table, frozen["ambiguous_symbols"], cased)
        seen_vectors = vectors[seen]
        ranked, theme = {}, " ".join(event["terms"])
        for coin in laggards:
            if coin not in names:
                continue
            mask = linked["coin_ids"].list.contains(coin).to_numpy()
            if not mask.any():
                continue
            query = f"{names[coin][1]} {names[coin][0]} {theme}"
            ranked[coin] = retrieve(visible.filter(pl.Series(mask)), seen_vectors[mask], query,
                                    encoder.encode([query], normalize_embeddings=True)[0], event["td"], top_k=top_k, rrf_c=rrf_c)
        evidence, used, chunks = [], 0, {}
        for place in range(top_k):
            for coin, found in ranked.items():
                if place < found.height and used < args.budget_chars:
                    row = found.row(place, named=True)
                    assert row["published_at"].date() <= event["td"]
                    text = row["text"][:400]
                    evidence.append({"chunk_id": row["chunk_id"], "asset": names[coin][0], "source": row["source"],
                                     "published_at": str(row["published_at"])[:10], "text": text})
                    chunks[row["chunk_id"]] = text
                    used += len(text)
        symbols = [names[c][0] for c in laggards if c in names]
        max_picks = min(frozen["execution"]["top_k"], len(laggards) - 1)
        messages = build_rank_prompt(theme, str(event["td"]), symbols, evidence, max_picks=max_picks)
        if args.save_inputs:
            args.save_inputs.mkdir(parents=True, exist_ok=True)
            snapshot = {"event_id": event["event_id"], "model": args.model, "symbols": symbols,
                        "max_picks": max_picks, "messages": messages, "evidence": evidence}
            (args.save_inputs / f"{event['event_id'].replace(':', '_')}.json").write_text(
                json.dumps(snapshot, ensure_ascii=False, indent=2)
            )
        if args.prepare_only:
            print(event["event_id"], "prepared", len(evidence), "passages", flush=True)
            continue
        t = time.time()
        try:
            out = rank_candidates(
                messages, client, chunks, {names[c][0]: list(names[c]) for c in names}, max_picks=max_picks,
            )
        except Exception as exc:
            out = {"status": "error", "response": None, "error": f"{type(exc).__name__}: {exc}"[:200]}
        sent_chars = sum(len(m["content"]) for m in messages)
        read = getattr(client, "prompt_tokens", None)
        if read is not None and read < sent_chars / 5:  # English runs about 4 characters a token
            raise SystemExit(f"{event['event_id']}: server read {read} tokens of a {sent_chars}-character prompt. Raise its context length "
                             "(Ollama: OLLAMA_CONTEXT_LENGTH=16384).")
        by_symbol = {v[0]: k for k, v in names.items()}
        picks = [{"coin_id": by_symbol.get(p.asset_alias), **p.model_dump()} for p in (out["response"].picks if out["response"] else [])]
        results.append({"event_id": event["event_id"], "td": event["td"], "status": out["status"], "error": out["error"], "n_laggards": len(laggards),
                        "n_evidence": len(evidence), "n_with_evidence": len(ranked), "abstain_reason": out["response"].abstain_reason if out["response"] else None,
                        "picks": picks, "max_picks": max_picks, "prompt_tokens": read, "seconds": round(time.time() - t, 1)})
        (out_dir / f"ranking_{args.tag}.partial.json").write_text(json.dumps(results, default=str, indent=1))
        print(event["event_id"], out["status"], [p["asset_alias"] for p in picks], results[-1]["seconds"], "s", flush=True)
if not args.prepare_only:
    (out_dir / f"ranking_{args.tag}.json").write_text(json.dumps({"model": args.model, "events_file": f"events{args.events_tag}.parquet",
    "definitions_sha256": events["definitions_sha256"][0],
    "settings": {"per_asset_top_k": top_k, "passage_chars": 400, "budget_chars": args.budget_chars, "max_laggards": args.max_laggards, "since_days": args.since_days},
    "events": results}, default=str, indent=1))
    if args.compare_to:
        for event in results:
            event_id = event["event_id"]
            expected = reference[event_id]
            picks = [p["asset_alias"] for p in event["picks"]]
            expected_picks = [p["asset_alias"] for p in expected["picks"]]
            matches = (event["status"], picks) == (expected["status"], expected_picks)
            print(f"{event_id}: {'match' if matches else 'differs'} | "
                  f"published {expected['status']} {expected_picks} | rerun {event['status']} {picks}")

# Data

All data in this folder comes from public, keyless sources. Nothing here needs an account or an API key.

## What is in Git

| Path | Size | What it is | Made by |
| --- | --- | --- | --- |
| `processed/replay/` | 20 KB | Synthetic fixture for the main demo page. Not real prices. | `python -m narrative.cli build-fixture` |
| `processed/pilot/events*.parquet` | small | Candidate events found by discovery in the two 2024 windows | `scripts/run_discovery.py` |
| `processed/pilot/review_sheet*.md` | small | Onset-day excerpts the human reviewers and the coherence classifier read | `scripts/run_discovery.py` |
| `processed/pilot/ranking_*.json` | small | Saved model rankings: picks, reasons, quoted citations, abstentions, errors | `scripts/run_ranking.py` |
| `processed/pilot/evaluation_*.csv` | small | Portfolio returns of each ranking and every baseline at 1, 7 and 28 days | `scripts/run_evaluation.py` |
| `processed/pilot/all_candidates_baseline.csv`, `pre_post_onset_z21.csv`, `onset_z21_audit.json` | small | Extra baselines and the onset z-score audit | `scripts/pilot_all_candidates.py`, `scripts/pilot_pre_post_returns.py`, `scripts/build_onset_zscore_pilot.py` |
| `processed/polymarket/` | small | Daily Polymarket prices for related contracts | `scripts/fetch_polymarket_history.py` |
| `processed/corpus/*.csv`, `summary.json` | small | Cleaning report and coverage by day for the text corpus | `scripts/build_corpus.py` |
| `processed/universe_volume_top200.parquet` | 84 KB | Point-in-time top 200 Binance pairs by volume | `scripts/build_universe.py` |
| `raw/pilot_recovery/` | 5 MB | Snapshot for the two reported cases: daily bars, symbol map, universe, fixed event tables, and the posts plus BGE embeddings that rankings retrieve from | copied from the full run |

`raw/` is in `.gitignore`. Only `raw/pilot_recovery/` is tracked, with `git add -f`.

## What is not in Git, and how to get it

The full text corpus (`processed/corpus/docs.parquet`, the embeddings, and Farcaster) is about 370 MB, and the raw downloads are more. Rebuild them with the commands in the README section "Text corpus and universe". The sources are Reddit (Arctic Shift), GDELT news titles, GitHub release notes, Farcaster, archived X posts (Wayback Machine), Binance daily bars, and Polymarket prices. `docs/data_sources.md` lists each source with its script, time stamp and limits. `docs/pilot_data_coverage.md` lists what was collected for the two pilot windows.

## Preprocessing

1. The fetch scripts store each document with its source time stamp, `published_at`, in UTC.
2. `scripts/build_corpus.py` runs the cleaning rules in `narrative.sources.clean`. They drop Farcaster replies, texts under 20 letters, generated price lines in news, tip and giveaway posts, non-English text, and repeated copies (the earliest copy stays). Raw files are never changed. `processed/corpus/cleaning_report.csv` counts what each rule dropped per source.
3. `narrative.sources.adapter` turns `docs.parquet` into the posts frame that discovery and retrieval read. Ticker linking uses the Binance symbol table. Common words such as `AI`, `ONE` and `ALL` link only as `$AI` or in capitals (`ambiguous_symbols` in `configs/frozen_definitions.yaml`).
4. `BAAI/bge-small-en-v1.5` (384 dimensions) embeds the text for clustering and retrieval.

Every read after that keeps only posts with `published_at` at or before the decision time. `tests/test_pipeline.py` checks that future posts never reach discovery or retrieval.

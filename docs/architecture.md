# Architecture

The pipeline has four stages. Each stage reads only data stamped at or before the decision time.

```
text corpus ──> 1 discover ──> 2 screen ──> 3 rank (LLM) ──> 4 evaluate
 (Reddit, news,    clusters +     leaders /     picks + quoted      returns vs
  GitHub, X ...)   spike rule     laggards      citations, or       baselines
                                                abstain
```

## Where each part lives

Core logic is in `src/narrative/`. Scripts in `scripts/` are thin command-line wrappers around it. The demo in `demo/` only reads saved artifacts and the same `src/` code. Tests are in `tests/`.

| Stage | Module | Main function | Settings |
| --- | --- | --- | --- |
| Data adapters | `sources/*.py`, `sources/clean.py`, `sources/adapter.py` | one fetcher per source, `to_posts` | `configs/sources.yaml` |
| 1 Discover | `discover.py`, `pilot.py` | `cluster_embeddings` (greedy cosine, 0.75), `spike_mask` (above 3σ over the prior 30 days), `discover_events` | `configs/frozen_definitions.yaml` |
| 2 Screen | `backtest.py` (formation return), `scripts/build_onset_zscore_pilot.py` (onset z-score) | `classify_assets` | top 3 leaders, laggards below the median, at least $1M median quote volume |
| Coherence filter | `scripts/classify_pilot_narratives.py` | one call per event and model | `configs/Modelfile.*` |
| 3 Retrieve | `retrieve.py` | `filter_chunks` (drops future posts), BM25 + dense cosine, `reciprocal_rank_fusion` (c = 60) | top 8 passages |
| 3 Rank | `rank.py` | `build_rank_prompt`, `rank_candidates`, `grounding_ok` | temperature 0, JSON schema, top 3 |
| 4 Evaluate | `pilot.py`, `backtest.py`, `rq3.py` | `evaluate`, `random_laggard_mean`, `bootstrap_mean`, `fit_priced_in` | next UTC open fill, 1/7/28-day exits, 20 bp round trip |
| Demo | `demo/app.py`, `demo/pages/1_Pilot_events.py` | Streamlit pages | none |
| Synthetic fixture | `fixture.py` | `build_replay` | none |

## Interfaces

- **Posts frame** (`sources/adapter.py`, `to_posts`): `post_id`, `published_at` (UTC), `source`, `subsource`, `text`, `url`. Discovery and retrieval read only this frame. `aliases_as_of` lists the tokens in the universe on a date.
- **Event row** (`data/processed/pilot/events*.parquet`): `event_id`, `window`, `t0` (onset day), `td` (decision day), `terms`, `spike_count`, `n_docs`, `leaders`, `laggards`.
- **LLM client** (`rank.py`): any object with `complete(messages) -> str`. `OpenAICompatibleClient` talks to Ollama or vLLM. `StubRanker` returns fixed answers for tests and the fixture.
- **Rank response** (`schemas.py`, `RankResponse`): `abstain`, `abstain_reason`, and `picks`. Each pick has `asset_alias`, `rank`, `score`, `reason`, and `citations` (`chunk_id` plus an exact `quote`).
- **Ranking file** (`data/processed/pilot/ranking_*.json`): `model`, `settings`, `definitions_sha256`, and one entry per event with `status` = `grounded`, `abstain`, `failed` or `error`.

## Prompts and model versions

| What | Where |
| --- | --- |
| Ranking prompt | `src/narrative/rank.py`, `SYSTEM_INSTRUCTION` and `build_rank_prompt`. `tests/test_pipeline.py::test_prompt_fixtures` pins it. |
| Coherence prompt | `scripts/classify_pilot_narratives.py`, the `prompt` string in the classify function |
| Reconstructed prompts of the reported runs | written by `scripts/run_ranking.py --save-inputs DIR` |
| Llama | `llama3.1:8b-instruct-q5_K_M` with 16,384 context and temperature 0 (`configs/Modelfile.llama-3.1-8b-pilot`) |
| Mistral | `mistral:7b-instruct-v0.2-q4_K_M`, same settings (`configs/Modelfile.mistral-7b-pilot`) |
| Embedder | `BAAI/bge-small-en-v1.5`, 384 dimensions |
| Runtime | Ollama 0.40.21 |

## Non-obvious choices

- **The rule sheet is hashed.** `configs/frozen_definitions.yaml` holds every threshold. Every result row stores its SHA-256, so a result can never silently mix two rule versions. `python -m narrative.cli hash-definitions` prints it.
- **Returns are withheld from the prompt.** The model sees text only (`withheld_from_prompt: [candidate_return_since_t0]`). Otherwise it could just pick momentum.
- **Abstention is a valid answer.** A model that says "the evidence does not support a pick" scores no portfolio, and it is not counted as a failure. A bad JSON answer or a quote that is not in the evidence is a failure, after one retry.
- **Citation check.** Each quote must be an exact span of a retrieved passage and must name the picked asset (`grounding_ok`). This checks the quote, not whether the reason is sound.
- **Information cutoff.** The decision day ends at 23:59:59 UTC (`retrieve.py`), and the trade fills at the next UTC open. A post with only a date (archived X) is stamped 23:59:59 that day (`xdata/normalize.py`).
- **Decision lag.** The decision day is 3 days after the onset (`decision_lag_days`), so leaders have time to move first.
- **Ambiguous tickers.** `AI`, `ONE`, `ALL` and similar words link only as `$AI` or in capitals.
- **Model cutoff.** Llama 3.1 8B has a December 2023 knowledge cutoff, and both pilot windows are in 2024.
- **Two screens.** The formation-return screen ranks tokens by the absolute return from onset to decision. The onset z-score screen (the one in the report) scores how unusual the onset-day return was against the token's own prior 21 days: z = (r₀ − μ₂₁) / σ₂₁.
- **Ollama cuts long prompts without an error.** `run_ranking.py` compares the prompt tokens the server read with the prompt length and stops if the server cut it.

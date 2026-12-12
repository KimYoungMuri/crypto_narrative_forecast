# Crypto narrative forecasting

The research design is in [docs/PLAN.md](docs/PLAN.md) and [docs/PLAN.pdf](docs/PLAN.pdf).

Point-in-time ranking of lagging tokens inside a crypto narrative. This is the COMS E6998-007 project. The pre-registered cell is Llama 3.1 8B Instruct, documents only, top 3, at 7 and 28 days, against random laggards from the same screen. The checked-in replay is a synthetic fixture so the demo runs without a GPU. It is not that cell.

## Install

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[demo,dev]"
```

Optional, only for the labeled-sample topic baseline: `pip install bertopic`. The walk-forward detector does not import it.

## One replay command

```bash
python -m narrative.cli build-fixture
streamlit run demo/app.py
# The "Pilot events" page shows the real 2024 events, the review state, and Polymarket prices up to each decision date.
```

Open the local URL Streamlit prints. Choose `2024-03-20` for a grounded pick with its citation. Choose `2024-04-02` for an abstention. Choose `1999-01-01` for a missing date.

## Definitions

`configs/frozen_definitions.yaml` is the rule sheet. Every result row stores its SHA-256.

```bash
python -m narrative.cli hash-definitions
```

`configs/pilot_events.yaml` lists collection windows. `accepted` stays false until two people sign off, and the file stores no forward returns.

## Pilot corpus

```bash
python -m narrative.cli fetch-pilot
```

This pulls Binance daily bars, a CoinGecko list and market-cap history, a GDELT sample, one Arctic Shift request, and recent go-ethereum releases. Each source records `ok` or `error` in `data/processed/fetch_log.parquet`. A failed source does not invent rows.

## Reproducible Experiments

### Reproduce the pilot results HTML report

From the repository root, use a Python environment with PyYAML installed. The [project installation](#install) includes it. Run these commands to regenerate [the pilot report](final_results/pilot_report.html) and check it:

```bash
python scripts/render_pilot_report.py
python scripts/render_pilot_report.py --check
```

The first command writes `final_results/pilot_report.html`. To verify the checked-in HTML byte for byte without writing anything, run only the second command on a clean checkout. Use `--output PATH` to render or check a different file.

Rendering works offline from Git-tracked inputs. It recalculates the coherence-filter metrics from saved labels, formats the pre/post-trade returns from the saved CSV, and carries the published return tables and chart through from the template. A fingerprint check stops rendering if the saved inputs change. The [pilot calculations guide](docs/pilot_reproduction.md) covers recomputing the fixed-case analysis.

### Reproduce the LLM narrative filtering results

The published [pilot event YAML](configs/pilot_events.yaml) contains 11 candidates and both models' saved reviews. The classifier sends each model the event ID, terms, and truncated onset-day excerpts from the checked-in [review sheet](data/processed/pilot/review_sheet_variant.md). The human acceptance labels stay in the YAML for scoring and are excluded from the prompts. Each model returns a classification (`coherent`, `incoherent`, or `uncertain`), its reasoning, and supporting sample numbers.

Use Python 3.11 or later and follow [Install](#install) for the Python dependencies. Install Ollama using its [official installation instructions](https://ollama.com/download). If it is not already running, start `ollama serve` in a separate terminal. From the repository root, download the two model variants and create the aliases used in the published run, each with a 16,384-token context and temperature zero.

```bash
ollama pull llama3.1:8b-instruct-q5_K_M
ollama pull mistral:7b-instruct-v0.2-q4_K_M

ollama create llama31-8b-q5-16k -f configs/Modelfile.llama-3.1-8b-pilot
ollama create mistral-v02-pilot-16k -f configs/Modelfile.mistral-7b-pilot
```

Run the classifier against the checked-in event YAML and review sheet:

```bash
python scripts/classify_pilot_narratives.py --output build/narrative-filter/pilot_events.yaml
```

Allow several minutes for the 22 model calls. A CPU-only verification run took about 18 minutes after the models were installed. The output contains fresh Llama and Mistral reviews for all 11 candidates and preserves the human labels. The script leaves the published YAML in place and reports how many of the 22 labels match it, listing any differences. If interrupted, rerun the same command to resume from the checkpoint beside the output. For an independent run, choose a new output path.

The filter keeps only `coherent` events. In the published run, Llama kept 7 of 11 candidates (F1 44.4%) and Mistral kept 4 of 11 (F1 66.7%). Exact labels and generated explanations can vary with the model runtime, even at temperature zero.

### Reproduce the Llama token rankings

The [pilot report](final_results/pilot_report.html) uses the onset-day z-score screen for the March meme-coin rally and the November US election. It also reports a November sensitivity run using the formation-return screen. These commands rerun Llama on the fixed candidate pools and reconstruct its evidence from the checked-in posts and passage embeddings in `data/raw/pilot_recovery/`.

Use the project environment from [Install](#install). Install the embedding dependencies from the repository root and use the Ollama setup above for the `llama31-8b-q5-16k` alias. Only Llama is needed for this step. The first run downloads `BAAI/bge-small-en-v1.5` to embed retrieval queries. The embedding model and Ollama weights are separate downloads.

```bash
python -m pip install -e '.[embed]'

python scripts/run_ranking.py \
  --model llama31-8b-q5-16k --data-dir data/raw/pilot_recovery \
  --events-tag _fixed_onset_z21 --budget-chars 10000 --tag llama_onset \
  --output-dir build/pilot-ranking --save-inputs build/pilot-ranking/onset-inputs \
  --compare-to data/processed/pilot/ranking_host_llama_onset_z21.json

python scripts/run_ranking.py \
  --model llama31-8b-q5-16k --data-dir data/raw/pilot_recovery \
  --events-tag _fixed_reviewed --event ai-agents-2024-11:142 \
  --budget-chars 10000 --tag llama_november_formation \
  --output-dir build/pilot-ranking --save-inputs build/pilot-ranking/formation-inputs \
  --compare-to data/processed/pilot/ranking_host_llama_november_reviewed.json
```

Inference took about 14 minutes across the three runs in a CPU-only verification with Ollama 0.40.21, after the models were installed. The commands save the new rankings and reconstructed prompts under `build/pilot-ranking/` and compare each run's grounding status and ordered tickers with the published JSON. The verification reproduced **PEPE → FLOKI → SOL** for March onset, **DOGE → XRP** for November onset, and **XRP → BTC** for November formation. The March formation-screen run had no grounded portfolio. The original complete Llama prompts were not archived, so exact agreement can depend on evidence reconstruction and the model runtime.

## Text corpus and universe

`docs/data_sources.md` has every source and its limits. `docs/pilot_data_coverage.md` has what was collected for the two pilot windows.

```bash
python scripts/build_universe.py      # Binance bars, point-in-time top 200 by volume
python scripts/fetch_github.py --window restaking-2024-03 --window ai-agents-2024-11 --extra-symbol VIRTUALUSDT
python scripts/fetch_reddit.py --window restaking-2024-03 --window ai-agents-2024-11
python scripts/fetch_gdelt.py  --window restaking-2024-03 --window ai-agents-2024-11
python scripts/fetch_farcaster.py --window restaking-2024-03 --window ai-agents-2024-11   # reads about 12.6 GB
python scripts/fetch_wayback_x.py --window ai-agents-2024-11   # archived tweets of the accounts in configs/sources.yaml
python scripts/build_corpus.py        # cleans and merges: docs.parquet, cleaning_report.csv, coverage_by_day.csv
python scripts/pipeline_check.py      # runs discover_events and retrieve on a slice; needs pip install -e ".[embed]"
```

Run `fetch_github.py` before the news and Farcaster fetches: it writes the ticker list their crypto filter reads.

Each script skips what it already has, so rerunning fills only the gaps. `narrative.sources.adapter` turns `docs.parquet` into the frames `discover.py` and `retrieve.py` read.

## Layout

- `src/narrative/discover.py` clusters a trailing window and applies the spike rule.
- `src/narrative/bertopic_baseline.py` is the labeled-sample comparison only.
- `src/narrative/retrieve.py` filters on `published_at`, then exact BM25 and cosine, fused with reciprocal rank fusion.
- `src/narrative/rank.py` is the zero-shot prompt and the OpenAI-compatible client used for vLLM.
- `src/narrative/backtest.py` and `rq3.py` are the event study and the priced-in regression.
- `notebooks/event_study.py` reads the fixture summary.
- `docs/` has the presentation map, the report map, and the TA log.

## Serving

vLLM is a separate process on a CUDA GPU. Point the client at it:

```bash
export NARRATIVE_LLM_BASE_URL=http://127.0.0.1:8000/v1
export OPENAI_API_KEY=EMPTY
# one model at a time, for example
# vllm serve meta-llama/Llama-3.1-8B-Instruct --max-model-len 16384
```

Weights for an 8B model in bf16 are about 16 GB, plus KV cache for a 16k context. One 24 GB GPU holds that model. Qwen3 and Gemma are comparison models, swapped in, and they do not replace the pre-registered cell. Qwen3 has no vendor-published cutoff.

## Tests

```bash
pytest
```

## Troubleshooting

- `Missing narratives.parquet`: run `python -m narrative.cli build-fixture`.
- CoinGecko or Arctic Shift returns an error in the fetch log: the pipeline still runs on the fixture. The keyless CoinGecko chart is the trailing 365 days, so a 2024 decision drops the valuation screen instead of using today's fully diluted value. Re-run `fetch-pilot` later. GDELT allows about one request every five seconds.
- vLLM connection refused: the demo does not need it. A live rank does. Start the server or keep using `StubRanker` in tests.
- BERTopic import error: expected until you install it for the labeled sample. Discovery does not need it.

### Historical replay demo

Open the checked-in [pilot demo](final_results/pilot_demo.html) in a browser. The HTML embeds the replay data and runs offline without Python, a server, or model inference. It shows saved model outputs and marks formation-screen retrieved passages as unavailable.

Regenerating the demo requires a local generator, its template, and additional pilot artifacts outside the Git checkout.

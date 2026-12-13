# Crypto narrative forecasting

The research design is in [docs/PLAN.md](docs/PLAN.md) and [docs/PLAN.pdf](docs/PLAN.pdf).

Point-in-time ranking of lagging tokens inside a crypto narrative. This is the COMS E6998-007 project. The pre-registered cell is Llama 3.1 8B Instruct, documents only, top 3, at 7 and 28 days, against random laggards from the same screen. The checked-in replay is a synthetic fixture so the demo runs without a GPU. It is not that cell.

## Quick start (5 minutes, no GPU, no API key)

You need Python 3.11 or later and about 1 GB of disk. The demo and the tests use only checked-in data.

```bash
git clone https://github.com/KimYoungMuri/crypto_narrative_forecast.git
cd crypto_narrative_forecast
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # optional: only the live model reruns read it
pytest                        # 68 tests, about 10 seconds
streamlit run demo/app.py     # opens http://localhost:8501
```

In the demo, enter the dates in [`demo/sample_inputs.json`](demo/sample_inputs.json):

| Input | Expected output |
| --- | --- |
| Decision date `2024-03-20` | Status `grounded`, first pick `DDD` with score 0.8 and a quoted passage |
| Decision date `2024-04-02` | Status `abstain`, with the model's reason |
| Decision date `1999-01-01` | A red error: no replay is stored for that date |
| Sidebar page "Pilot events" | The 11 real 2024 events, 2 accepted by two reviewers, with Polymarket prices up to each decision date |

The replay on the main page is a synthetic fixture, so the demo runs without a model. The real 2024 results are in [`final_results/`](final_results/README.md). To see them without Python, open [`final_results/pilot_demo.html`](final_results/pilot_demo.html) in a browser.

### Hardware and cost

| Task | Hardware | Time | Cost |
| --- | --- | --- | --- |
| Demo and tests | Any laptop, CPU only | under 1 minute | $0 |
| Rerun the Llama rankings | 16 GB RAM, CPU only, Ollama 0.40.21, about 6 GB of model weights plus 130 MB for the embedder | about 14 minutes for three runs | $0 |
| Rerun the coherence filter (Llama and Mistral) | Same, plus 4.4 GB for Mistral | about 15–20 minutes | $0 |
| Rebuild the text corpus | Network; Farcaster reads about 12.6 GB | hours | $0. The optional X archive (`TWITTERAPI_IO_KEY`) is a paid service and is off by default. |

No step calls a paid API. Every model runs locally.

## Where to find each part

| You want | Go to |
| --- | --- |
| How the system fits together | [`docs/architecture.md`](docs/architecture.md) |
| Results, baselines, metrics, sample outputs, failure cases | [`final_results/README.md`](final_results/README.md) and [`final_results/pilot_report.html`](final_results/pilot_report.html) |
| Experiment scripts (each run in the report) | [`scripts/`](scripts/), commands in [Reproducible experiments](#reproducible-experiments) |
| Rule sheet with every threshold | [`configs/frozen_definitions.yaml`](configs/frozen_definitions.yaml) |
| Model versions and settings | [`configs/Modelfile.llama-3.1-8b-pilot`](configs/Modelfile.llama-3.1-8b-pilot), [`configs/Modelfile.mistral-7b-pilot`](configs/Modelfile.mistral-7b-pilot) |
| Prompts | `src/narrative/rank.py` (ranking), `scripts/classify_pilot_narratives.py` (coherence filter) |
| Data sources, access, preprocessing | [`data/README.md`](data/README.md), [`docs/data_sources.md`](docs/data_sources.md) |
| TA feedback and what changed | [`docs/ta-feedback.md`](docs/ta-feedback.md) |
| Course report (Canvas) | [`docs/final_report.md`](docs/final_report.md), printable [`docs/final_report.html`](docs/final_report.html) |
| Presentation deck | [`slides/crypto_narrative_forecasting.pptx`](slides/crypto_narrative_forecasting.pptx) |
| Repo rubric, line by line | [Canvas repo rubric](#canvas-repo-rubric) |
| Sample demo inputs | [`demo/sample_inputs.json`](demo/sample_inputs.json) |
| Settings for live models | [`.env.example`](.env.example) |

## Install

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[demo,dev]"     # same as pip install -r requirements.txt
```

`requirements.txt` lists the versions the tests passed on (Python 3.12). Copy `.env.example` to `.env` to point the ranker at a local Ollama or vLLM server. The demo and tests read no environment variables.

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

## Reproducible experiments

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
- `notebooks/event_study.py` prints the synthetic fixture and the checked-in pilot return tables.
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

| File | Level | What it checks |
| --- | --- | --- |
| `tests/test_pipeline.py` | Unit | Clustering, spike rule, point-in-time filter, BM25 and fusion, prompt text, JSON schema, citation check, laggard screen, returns |
| `tests/test_sources.py`, `tests/test_xdata.py` | Unit | Source adapters, cleaning, ticker linking, X archive parsing |
| `tests/test_pilot.py`, `tests/test_classify_pilot_narratives.py`, `tests/test_render_pilot_report.py` | Unit | Pilot evaluation, coherence-filter scoring, report rendering |
| `tests/test_integration.py` | Integration | The fixture build writes all four artifacts and matches the checked-in replay. The CLI rejects bad commands. The ranker handles a closed server, malformed JSON, and two bad answers in a row. |
| `tests/test_demo_smoke.py` | Demo smoke | Runs both Streamlit pages headless with every sample input, including a missing date and a missing fixture |

## Known limitations

- Two accepted events. No result is statistically significant; the rule sheet asks for 30 events before any claim.
- The laggard pools are small (4 tokens in March, 3 in November), so the model's pick differs from "buy every laggard" by one token.
- The onset z-score screen was chosen after other results were seen. Treat the comparisons as exploratory.
- The citation check proves the quote is real and names the token. It does not prove the reasoning.
- The original Llama prompts were not archived. Reruns rebuild them from the snapshot and reproduced the same picks, but exact output can depend on the runtime.
- Text sources have gaps: X is only partly archived, and Reddit and news coverage varies by day (`docs/pilot_data_coverage.md`).
- Token valuation was not screened, because point-in-time market caps were not available for free.

## Canvas repo rubric

Each line of the 30-point repo rubric, and the file a grader can open.

| Criterion | Points | Where it is met |
| --- | ---: | --- |
| Clean and organized code structure | 2 | [`docs/architecture.md`](docs/architecture.md). Stages live in `src/narrative/`, commands in `scripts/`, demo in `demo/`. |
| Comprehensive documentation | 2 | This file, [`docs/architecture.md`](docs/architecture.md), [`data/README.md`](data/README.md), [`docs/data_sources.md`](docs/data_sources.md). |
| Unit tests and error handling | 2 | `tests/test_pipeline.py` and the unit files in [Tests](#tests). Bad JSON, a closed server, and a missing date each have a test. |
| Code optimization | 2 | Clustering keeps one growing centroid array (`src/narrative/discover.py`). Retrieval is exact BM25 plus cosine on the chunks already inside the decision date, not an approximate index. Fetchers skip files they already wrote. |
| Successful implementation of proposed features | 2 | Discover, screen, retrieve, rank-or-abstain, and the return table. Real 2024 outputs are in [`final_results/README.md`](final_results/README.md). |
| Robust error handling | 2 | `rank.py` retries once, then records `failed` rather than a fake abstention. `run_ranking.py` stops if Ollama truncates the prompt. A source that errors is logged and does not invent rows. |
| Performance optimization | 2 | Same centroid array: a window that did not finish now takes about two minutes. Embeddings are stored once as float arrays under `data/raw/pilot_recovery/fixed_corpus/`. The demo reads saved artifacts and does not call a model. |
| Integration testing | 2 | `tests/test_integration.py` builds the fixture end to end and checks it against the checked-in replay. `tests/test_demo_smoke.py` drives both Streamlit pages. |
| Reproducible experiments | 2 | [Reproducible experiments](#reproducible-experiments). `python scripts/render_pilot_report.py --check` rebuilds the HTML from tracked inputs. |
| Well-documented experimental setup | 2 | [`docs/pilot_reproduction.md`](docs/pilot_reproduction.md), the Modelfiles, and [`docs/architecture.md`](docs/architecture.md). |
| Clear presentation of results | 2 | [`final_results/README.md`](final_results/README.md) and [`final_results/pilot_report.html`](final_results/pilot_report.html). |
| Analysis scripts and notebooks | 1 | `python notebooks/event_study.py` and [`notebooks/event_study.ipynb`](notebooks/event_study.ipynb). They read the evaluation CSVs. |
| Clear installation instructions | 2 | [Quick start](#quick-start-5-minutes-no-gpu-no-api-key). |
| Environment setup guide | 2 | The hardware table above, [`.env.example`](.env.example), and [Serving](#serving). |
| Usage examples and demonstrations | 2 | [`demo/sample_inputs.json`](demo/sample_inputs.json) and [`final_results/pilot_demo.html`](final_results/pilot_demo.html). |
| Troubleshooting guide | 1 | [Troubleshooting](#troubleshooting). |

## Troubleshooting

- `Missing narratives.parquet`: run `python -m narrative.cli build-fixture`.
- CoinGecko or Arctic Shift returns an error in the fetch log: the pipeline still runs on the fixture. The keyless CoinGecko chart is the trailing 365 days, so a 2024 decision drops the valuation screen instead of using today's fully diluted value. Re-run `fetch-pilot` later. GDELT allows about one request every five seconds.
- vLLM connection refused: the demo does not need it. A live rank does. Start the server or keep using `StubRanker` in tests.
- BERTopic import error: expected until you install it for the labeled sample. Discovery does not need it.
- `definitions_sha256` mismatch in a test: the rule sheet changed after the fixture was built. Run `python -m narrative.cli build-fixture` again.
- `run_ranking.py` stops with a truncation error: Ollama read fewer prompt tokens than were sent. Create the model from the Modelfile (it sets a 16,384-token context) or set `OLLAMA_CONTEXT_LENGTH=16384`.
- `URLError: Connection refused` from the ranker: no model server is running at `NARRATIVE_LLM_BASE_URL`. Start `ollama serve`, or use the demo, which needs no server.
- Port 8501 in use: `streamlit run demo/app.py --server.port 8502`.
- Slow first ranking run: the embedder downloads once (about 130 MB) to `~/.cache/huggingface`.

### Historical replay demo

Open the checked-in [pilot demo](final_results/pilot_demo.html) in a browser. The HTML embeds the replay data and runs offline without Python, a server, or model inference. It shows saved model outputs and marks formation-screen retrieved passages as unavailable.

Regenerating the demo requires a local generator, its template, and additional pilot artifacts outside the Git checkout.

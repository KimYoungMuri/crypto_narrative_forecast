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

## Rebuild the pilot report

With the project dependencies installed, generate `pilot_report.html` at the repository root from the saved results and the presentation template:

```bash
python scripts/render_pilot_report.py
python scripts/render_pilot_report.py --check  # compare without writing
```

Use `--output PATH` to render or check a different file. The renderer needs no raw corpus, model, or network access. The template preserves the published return tables and chart, including their original rounding, and contains interpretation written for these particular results; if an input changes, rendering stops until the narrative is reviewed and the fingerprint is updated.

For a reproducible checkout, commit `scripts/render_pilot_report.py`, `scripts/templates/pilot_report.html`, `scripts/templates/pilot_report.sha256`, `configs/pilot_events.yaml`, and these files under `data/processed/pilot/`:

- `evaluation_host_llama_onset_z21.csv`, `evaluation_host_llama_november_reviewed.csv`, `evaluation_host_mistral_onset_z21.csv`
- `all_candidates_baseline.csv`, `pre_post_onset_z21.csv`, `onset_z21_audit.json`
- `ranking_host_llama_onset_z21.json`, `ranking_host_mistral_onset_z21.json`, `ranking_host_llama_november_reviewed.json`

The report also links to `pilot_report_reference.html`, `data/processed/pilot/review_sheet_variant.md`, `scripts/classify_pilot_narratives.py`, `docs/local_mistral.md`, and `docs/report_draft.md`; retain those files for working links. The generated report itself need not be committed to rebuild it.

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

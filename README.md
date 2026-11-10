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

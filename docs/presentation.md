# Presentation map (30%)

Signup is on the course spreadsheet. Present on Dec 7. Stay on the proposal: three stages, crypto first, no live trading, no fine-tuning.

## Problem statement (10%)

- Prices move in narratives. Dashboards measure volume of talk, not which related asset has not moved.
- Lopez-Lira and Tang score one asset's own headline. This project ranks the laggards inside a narrative.
- Research questions: does the ranking beat non-generative baselines at 1 day, 1 week, and 4 weeks; which model and context; does narrative momentum survive a control for the leaders' already-realized return.
- Hypothesis: any edge shows at 1–4 weeks. The 1-day horizon is a negative control.
- Scope: top 200, 2024–2026, offline. Equities and Polymarket are a transfer test after the crypto pilot.

## Contributions (10%)

- The candidate set is built without the model under test, from a trailing-window cluster and a deterministic ticker link.
- The information set closes at the decision close. The fill is the next UTC daily open.
- Retrieval is exact BM25 plus a dense bi-encoder, fused with reciprocal rank fusion, because tickers and paraphrases fail in different ways and an approximate index can miss the true neighbor on a small set.
- Serving is vLLM, one model at a time, with grammar-constrained JSON. Weights are not updated.

## Evaluation (10%)

- Primary comparison, pre-registered: Llama 3.1 8B Instruct, documents only, top 3, 7-day and 28-day excess log return versus random laggards from the same screen, net of 20 bps.
- Other baselines from the proposal: same category, market-cap matched, already-moving leaders. BTC excess is a robustness column.
- Constraint pass rate: liquidity, timestamp, schema, supporting citation. Also the grounding rate.
- Bootstrap intervals on the pilot are labeled descriptive. Significance language waits for 30 events.
- Two case studies from the replay, plus the error taxonomy: missing evidence, wrong ticker, citation does not support the claim, schema failure, suspected look-ahead.
- The synthetic fixture in `data/processed/replay` is a code path. Say that on the slide. It is not the Llama result.

## What we will not claim

- No LoRA, RLHF, or GRPO. The proposal excluded fine-tuning.
- No MMLU or GLUE score. Those do not measure a point-in-time return.
- Anonymized prompts are an ablation. Masking names does not by itself remove look-ahead.

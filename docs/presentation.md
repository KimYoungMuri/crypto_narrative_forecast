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

## What the pilot found (slides for Dec 7)

1. **Data.** 215,380 cleaned documents over 128 days: Reddit 89,734, GDELT news titles 83,319, GitHub releases. Farcaster (534k casts) kept apart: half is machine-written filler. X: archived tweets only, no scraping. Polymarket: every on-chain fill since 2022. Sources: `docs/pilot_data_coverage.md`, `docs/polymarket_data.md`.
2. **Stage 1 on real text.** Frozen rule: 70 events, mostly general market talk (BTC record, election, meme coins, wallet help). Ticker links ignored case, so "people" and "not" became tokens (PEOPLE in 18 events, NOT in 19).
3. **One rule fix, decided before returns.** Tickers in capitals or after `$`, and the onset on the first spike day that names 4 tokens: PEOPLE 18 → 0, NOT 19 → 1, single-post events 9 → 4. Recorded in `docs/pilot_run.md`.
4. **The finding.** Neither target narrative is a rankable event. Restaking talk spreads over many clusters and never spikes. The AI-agent cluster spikes on 2024-11-07, but its tokens (VIRTUAL, AI16Z, GOAT) were not on Binance, so it has 1 laggard. Of 11 candidates with 4 or more laggards, the first read finds no single-narrative event except perhaps the 2024-03-04 meme-coin rally. We report that, and we do not tune the rule until it finds what we expected.
5. **Polymarket.** Two thin contracts in the restaking window (EigenLayer and ether.fi airdrops), none for AI agents. Too thin for the transfer test, so it is a case study and a limitation.
6. **Stage 3, pre-registered Llama 3.1 8B.** 11 events: 0 picks (7 abstain "missing evidence" with 32 to 69 passages each, 4 schema failures: abstain and picks at once). Frozen-rule events: 1 of 17 ranked, unsupported. Exploratory Mistral 24B: 9 of 11 grounded, 23 picks, about 5 supported on a reading (presale ads, complaint posts, month-old lists, KSM from "Shytoshi Kusama"). Lesson: the 8B abstains, the 24B over-claims, and the automatic grounding check passes both. Report a hand-labeled grounding rate.
7. **Demo.** `streamlit run demo/app.py`, page "Pilot events": the event, its posts, leaders and laggards, and the airdrop contracts up to the decision date. Nothing after the decision date is shown.
8. **Next.** Two reviewers mark `configs/pilot_events.yaml`. Then Llama 3.1 8B ranks the accepted events, and `run_evaluation.py` reads the returns.

## What we will not claim

- No LoRA, RLHF, or GRPO. The proposal excluded fine-tuning.
- No MMLU or GLUE score. Those do not measure a point-in-time return.
- Anonymized prompts are an ablation. Masking names does not by itself remove look-ahead.

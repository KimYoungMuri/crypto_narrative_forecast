# Crypto narrative forecasting — research design

Course project for COMS E6998-007 (Fall 2026). Team: Ariel Ben Avi (data, demo), Udai Nagpal (LLM stages, model comparison), Young Kim (priced-in test, backtest, equities and Polymarket). Live trading, fine-tuning, and price-only foundation models stay out.

This file is the design the code follows. The checked-in replay under `data/processed/replay` is a synthetic fixture so the demo runs without a GPU. It is not the pre-registered Llama result.

## How the project is graded

The Fall 2026 deliverables deck is the rubric. A final project that leaves the proposal topic costs the whole team the proposal points (10%). Three people is the recommended team size. TAs are Aman Upganlawar, Mayur Suhas Kulkarni, and Himanshu Jhawar. Suggestions from team meetings count only if the report or demo shows how they were handled. Log them in `docs/ta-feedback.md`.

- Proposal, 10%. Already submitted. Stay on the three-stage crypto pipeline, the walk-forward evaluation, and the stated out-of-scope list.
- Presentation, 30%. Problem statement 10% (domain, what one-asset sentiment papers miss, the three research questions, scope). Contributions 10% (the second-order ranking task, the point-in-time information set, the serving and retrieval design). Evaluation 10% (baselines, ablations, bootstrap intervals, case studies, an error taxonomy, limitations). Present Dec 7. The slide map is `docs/presentation.md`.
- Report, 15%. Due Dec 15. Format 1%, literature 4%, methodology 5%, results 4%, writing 1%. The methodology points ask for data, architecture, and training or optimization. That last phrase is the prompt-iteration loop and the retrieval settings, not a weight update. The section map is `docs/report.md`.
- Demo, 30%. Code quality 15% and functionality 15%. The replay has to run, and bad dates and abstentions have to be handled.
- GitHub, 15%. Reproducible experiments 10%. A step-by-step tutorial 5%. Due Dec 15 with the report.

An older lecture slide (team of 2, project worth 40% of the course) is from a previous offering. This deck is the one that applies.

## What the lectures change

Retrieval follows Lecture 4. Tickers and contract names are exact strings, which is where keyword search wins. Paraphrases of a narrative are where dense search wins. Retrieve with BM25 and with the bi-encoder, fuse the ranks with reciprocal rank fusion, and keep source id, asset, heading, and `published_at` on every chunk. Search is exact. The candidate set per decision date is small, and approximate nearest-neighbor search can return the wrong neighbor. A cross-encoder rerank is optional and only runs on the fused candidate list. It cannot recover a passage that neither list returned.

The ranker prompt uses four blocks: instruction, context, input, and a checkable output schema. Retrieved passages sit inside delimiters so a post cannot override the instruction. The primary prompt is zero-shot. Few-shot examples of past winners would teach the model which names worked. Chain-of-thought is an ablation, not the headline run. Valid JSON is not evidence. The model abstains when the passages are missing, about a different asset, or in conflict. A citation has to be a span of a retrieved chunk and has to name the asset or the mechanism the rank claims. Four fixtures lock this before anyone looks at returns: a supported pick, an abstention, a schema failure, and a citation that does not support the claim. Stop editing the prompt when the fixtures pass.

Lectures 6 and 9 (instruction tuning, LoRA, RLHF, GRPO) are not the project. The proposal excluded fine-tuning because there are not enough labeled narratives. The report says this in a paragraph: no reward model, no preference pairs, no adapters. Serving is vLLM, one model at a time, with grammar-constrained JSON. The serving writeup includes the memory arithmetic for the chosen weight precision and context length.

Lecture 8's GLUE, MMLU, HELM, and BIG-bench scores are the wrong score for this task. Use a constraint pass rate instead. Constraints are the liquidity screen, the timestamp filter, a valid schema, and a supporting citation. Report the fraction of constraints passed and the fraction of picks that pass all of them. Also report a grounding rate: the share of stated reasons whose cited span supports them. The error taxonomy is missing evidence, wrong ticker link, citation does not support the claim, schema failure, and suspected look-ahead. Bootstrap intervals on the 5–7 pilot events are descriptive. Significance language waits for 30 or more events.

## What the result is allowed to claim

The question is whether, after a narrative has already moved its leaders, an LLM's ranking of the tokens that have not moved yet beats simple baselines at 7 and 28 days. One-day results are a negative control. The hypothesis says noise dominates there.

Most LLM-finance papers, including Lopez-Lira and Tang (arXiv:2304.07619), score one asset's own headline and trade the next day. This project is the cross-section inside a narrative. Glasserman and Lin (arXiv:2309.17322) is the anonymization ablation. Sarkar and Vafa (SSRN 4754678) is the constraint that ablation does not remove: masking names still left GPT-4 able to identify the firm about 70% of the time. A return claim needs a model whose vendor-published cutoff is before the event.

Pre-register one cell before looking at the grid. Everything else is exploratory.

- Model: `meta-llama/Llama-3.1-8B-Instruct`. Model card cutoff is December 2023, so the 2024–2026 sample is after training.
- Prompt: retrieved documents only. The candidate's own return defines the laggard set and is withheld from this prompt. A second prompt that includes returns is an ablation.
- Portfolio: equal-weight top 3, enter at the next UTC daily open after the decision close.
- Horizons: 7 and 28 days. The 1-day horizon is reported and is not the claim.
- Benchmark: random draw of 3 names from the same filtered laggard set, 200 draws per event. Also report the proposal's other baselines (same CoinGecko category, market-cap matched, already-moving leaders).
- Metric: mean excess log return of the LLM book over that random book, net of 20 bps round-trip, with a percentile bootstrap over events.

Qwen3 is the stronger open model for the quality comparison, served one model at a time through vLLM. Its technical report does not publish a cutoff, so its numbers go in the grid and do not support the headline. Gemma 3 12B is the optional third open model. Google's card says August 2024, so only events after that date are clean for it. One cheap API model, temperature 0, stays inside the $100 cap. Reasoning modes stay off. Structured output is checked with Pydantic, then retried once.

## Information set

A decision date `td` may use text and prices with timestamps at or before 23:59:59 UTC on `td`. The fill is the open of the next daily bar. Same-bar closes are lookahead.

Posts, docs, and releases, together with Binance daily bars, form the information set through the decision close. That set defines the event and the laggard list. The LLM ranks with citations. The fill is the next day's open.

BERTopic's `topics_over_time` fits topics on the full corpus, and its default global tuning mixes future words into past labels. Use BERTopic only as the labeled-sample baseline. Discovery for the backtest clusters only documents dated on or before `td`, then applies the spike rule.

The event sample is built without the model under test. Otherwise the LLM selects its own test set.

- A narrative event is a trailing-window cluster whose daily post count exceeds 3 standard deviations of its own prior 30 days and that co-mentions at least 4 universe tokens. Onset `t0` is the first spike day. Decision date `td = t0 + 3` days. These rules are frozen in `configs/frozen_definitions.yaml`, and every result row stores that file's SHA-256.
- Token links for inclusion are deterministic: CoinGecko id, symbol, and name, with a hand denylist for ambiguous tickers (`AI`, `ONE`, `FOR`, `MEME`, and similar). The stage-1 LLM still emits a schema-validated name and token map. That map is scored with precision and Cohen's kappa against a double-labeled sample. It does not add names to the return test.
- Leaders are the three linked tokens with the largest absolute log returns from `t0` to `td`. A laggard is a linked non-leader whose absolute log return over that window is strictly below the median absolute log return of linked tokens with available returns. Laggards need median daily quote volume of at least $1M and must pass the point-in-time market-cap screen when available. If historical market cap is missing, drop the valuation screen. Live CoinGecko fully diluted value is today's value and cannot be used.
- Universe is the top 200 by market cap as of `td`, not as of today. A today-top-200 universe is survivorship. The keyless CoinGecko chart we could pull is the trailing 365 days from 2025-11-11, so 2024 decisions use the volume-rank fallback and say so.

## Stack

Python 3.12. Parquet is the warehouse. Polars for transforms. No database server and no hosted vector database. After the timestamp filter, retrieval is BM25 plus cosine, fused with reciprocal rank fusion. Exact search, in memory.

- Prices: Binance public monthly spot `1d` klines.
- Market cap, categories, project links: CoinGecko `market_chart` and the coins list.
- Social, pilot: Arctic Shift for a fixed subreddit list. Farcaster waits. The public casts dump is 27 GB and stops on 3 Oct 2025.
- News: GDELT DOC 2.0 titles and snippets, queried with an end date of `td`. The first pulls were rate-limited. The fetch log records that. No articles were invented.
- Project text: GitHub releases and READMEs for repos linked from CoinGecko.
- Embeddings: `BAAI/bge-small-en-v1.5`, frozen for discovery and retrieval.
- Stage-2 sentiment is a frozen small encoder, not the ranker. Attention, source entropy, and novelty are arithmetic.
- Demo: Streamlit over precomputed Parquet. The replay date does not call a model.
- The Mac talks to vLLM through an OpenAI-compatible endpoint. One 24 GB GPU holds Llama 3.1 8B in bf16. `max_model_len` around 16k.

Stage 2 stays non-generative on purpose. Narrative momentum has to be computable without the ranker, or the model comparison and the priced-in test are the same experiment.

## Young's test

RQ1 is an event study. Both legs pass the same liquidity and laggard screens. Excess versus leaders is the already-moving baseline. The success criterion is excess versus random laggards from the same set. Also report excess versus BTC.

RQ3 is across events, because narrative momentum does not vary inside an event.

- Outcome: equal-weight forward log return of the laggard basket at 7 and 28 days.
- Regressors: attention z-score, novelty, source entropy, leaders' return from `t0` to `td`, and BTC's forward return over the same horizon.
- "Priced in" means the attention and novelty coefficients shrink once the leaders' already-realized return is included.
- Estimator: OLS with HC1 standard errors. With a pilot of 5–7 events, the fit is descriptive.
- Overlapping events: the primary statistic is the event-level mean. A calendar book, gross exposure capped at 1, is a demo chart.

Secondary markets are an adapter after the crypto pilot runs. Equities use SEC EDGAR filings. Polymarket uses related contracts as the laggards of a narrative. If liquidity or history blocks a clean test, write that down.

## Tests that protect the claim

- Retrieval returns no chunk with `published_at` after `td`.
- A ticker query is found by BM25, and a paraphrase is found by the dense index. Fusion does not invent a third document.
- Fills use the next bar's open.
- The candidate set is identical if the LLM client is replaced with a stub.
- The definitions hash in the result file matches the frozen config.
- One synthetic event with a known leader, a known laggard, and a future document that must not be retrieved.
- The four prompt fixtures: supported pick, abstention, schema failure, citation that does not support the claim.

## Pilot status

Collection windows are in `configs/pilot_events.yaml`. `accepted` stays false until two people sign off, and that file stores no forward returns. Hand-labeling famous winners after the fact is selection bias.

Downloaded so far: Binance daily bars for 15 pairs in March 2024, November 2024, and January 2025; the CoinGecko coin list; 365 days of market cap for five large coins starting 2025-11-11; 20 Arctic Shift posts; 5 go-ethereum releases. GDELT returned rate-limit errors.

For the Dec 7 presentation, the evaluation slice is the pilot table, the constraint pass rate, two case studies, and the error taxonomy. The contributions slice is the point-in-time ranking task and the hybrid retriever. The literature section is Shiller, BERTopic, Lopez-Lira and Tang, Glasserman and Lin, Sarkar and Vafa, and BloombergGPT as the domain-pretraining alternative this project does not attempt.

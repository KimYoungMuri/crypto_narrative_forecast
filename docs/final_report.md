# Crypto narrative-driven forecasting with LLMs

COMS E6998-007, Fall 2026. Ariel Ben Avi (ab5884), Udai Nagpal (ugn2000), Young Kim (yk3057). December 13, 2026.

The question is whether, after a narrative has already moved its leading tokens, an LLM can rank the related tokens that have not moved yet, and whether that ranking beats simple baselines over the next day, week, and four weeks. We build a point-in-time pipeline that discovers narrative events from public text, screens liquid laggards, and asks a local LLM to rank them with quoted evidence. Two human reviewers accepted 2 of 11 candidate events from 2024. On those two events Llama 3.1 8B Instruct returned a grounded portfolio. Mistral 7B Instruct abstained on both. With two events, every number below is a case study. The rule sheet withholds significance language until there are at least 30 events.

## 1. Question and scope

Crypto prices move with narratives that show up in posts, news, forums, and code before they show up evenly in every related token. Dashboards such as LunarCrush measure how loud a token is. They do not say which related token has not reacted. Most LLM-for-finance work scores one asset's own headline and trades the next day (Lopez-Lira and Tang, 2023). This project asks about the cross-section inside one narrative.

Three questions, fixed before the return tables:

- RQ1. After a narrative has moved its leaders, do an LLM's top-ranked laggards beat non-generative baselines at 1, 7, and 28 days?
- RQ2. Which model, and which text, drives the ranking?
- RQ3. Does narrative momentum predict later returns after controlling for the move that has already happened?

The hypothesis was that any edge would show up at one to four weeks, not at one day, and that it would show up when the link to the narrative is in the documents rather than in the price. Live trading, weight updates, and price-only forecasting models are out of scope. Equities were not run. Polymarket is a case study: the contracts that match these windows are too thin to be a second return test.

The pre-registered ranking cell is Llama 3.1 8B Instruct, documents only, top 3, at 7 and 28 days, against random laggards from the same screen. The 1-day horizon is reported and is not the claim. A second screen, the onset-day z-score, was added after other runs had been seen. Those rows are labeled exploratory in the result files. Both screens are in the tables so the choice is visible.

## 2. Related work

Shiller (2017) treats narrative as a cause of economic fluctuations, spread by telling and retelling. The pipeline is an attempt to measure one such telling in crypto text and to ask whether the last tokens in the telling still have a return.

Grootendorst's BERTopic (2022) is the usual way to name themes in a corpus. Its dynamic-topic step fits the topic model on the whole corpus, and the default time smoothing mixes words from other dates into a day's label. We do not use it to build the event set. It remains available as a labeled-sample baseline (`src/narrative/bertopic_baseline.py`). Discovery clusters only documents dated on or before the decision.

Lopez-Lira and Tang (2023) prompt ChatGPT on a firm's headline and predict the next day's return, using a sample after the model's knowledge cutoff. That is a one-name sentiment score. Our target is the names inside a narrative that have not moved yet. Their paper is also why the model is not asked to do arithmetic: the returns are computed in code and, in the primary prompt, withheld.

Glasserman and Lin (2023) show that an LLM backtest can mix a look-ahead effect with a distraction effect, and they anonymize company names to separate the two. Sarkar and Vafa (2024) show that masking is not enough: a model can still name the firm from context, and an instruction to ignore the future does not remove the leak. The practical consequence is to prefer a model with a published cutoff before the sample. Llama 3.1 8B Instruct's model card gives December 2023. Both pilot windows are in 2024.

Wu et al. (2023) take the other route and pretrain BloombergGPT on financial text. We do not. Two labeled events are not a pretraining corpus, and the proposal ruled weight updates out. Kwon et al. (2023) is the serving design the proposal named (PagedAttention, vLLM). The published rankings were run through Ollama on a laptop, at temperature 0, because that run is reproducible without a GPU rental. The client in `rank.py` is the same OpenAI-compatible interface a vLLM server would use.

## 3. Data

Two windows of 64 days: 31 January–3 April 2024, and 1 October–3 December 2024. Each holds the month under study, a 30-day baseline, and the 3-day decision lag. After cleaning, `docs.parquet` has 215,380 documents.

| Source | In the corpus | Coverage |
| --- | ---: | --- |
| Reddit, Arctic Shift, 12 subreddits | 89,734 | All 128 days. About half of bodies are removed or deleted, so the title is often the text. |
| GDELT crypto news titles | 83,319 | All 128 days. Titles only. |
| GitHub release notes | 41,751 rows; 1,516 and 1,300 inside the two windows | 315 tokens that entered the volume top 200. Many projects publish no release body. |

Cleaning uses only the document's own text: length, generated price lines, giveaway mechanics, a crude English filter, and duplicate text, keeping the earliest copy. A read of 40 random Reddit posts found 40 about crypto, and about 47 of 50 news titles. Fluent spam remains, especially on r/CryptoMoonShots.

Farcaster contributes 533,986 cleaned top-level casts and is stored separately. It is more than twice the rest of the corpus, and about half of a sample read by eye was generic machine-written filler, so it is not in discovery. Archived tweets of nine project accounts are evidence text only. They are not a volume series. No like or view count is used. Those counts would be read today, after the decision.

Prices are Binance daily USDT bars. The universe on a date is the top 200 names by trailing quote volume. Point-in-time market cap for 2024 was not available on the free CoinGecko tier, and today's fully diluted value would be look-ahead, so the valuation screen in the proposal is dropped and the deviation is recorded. The cost is real: AI16Z and GOAT, leaders of the November AI-agent trade, never had a Binance USDT pair and cannot be candidates.

Polymarket history comes from the public fill dataset `SII-WANGZJ/Polymarket_data`. The restaking window has two airdrop contracts, mostly under $2,000 of volume a day. The AI-agent window has no related contract with real volume. That is too thin for the transfer test. The prices are in the demo as a case study (`docs/polymarket_data.md`).

## 4. Method

Every threshold lives in `configs/frozen_definitions.yaml`. Each result row stores a label for the rule version that produced it. The onset z-score rows are tagged `exploratory+cased+fixed-case+onset-z21-log-population-v1`.

**Discover.** Documents are embedded once with `BAAI/bge-small-en-v1.5` (384 dimensions, frozen). Clustering is greedy cosine at 0.75, and a point is compared only with clusters already opened, in time order. A day is an onset when the cluster's count exceeds 3 standard deviations of its own prior 30 days and the posts that day name at least four universe tokens. The decision date is the onset plus 3 days. Tickers count only in capitals or after `$`, so the words "people" and "not" do not link ConstitutionDAO and Notcoin.

**Screen.** Leaders are the linked tokens with the largest move into the decision. Laggards are the linked tokens below the median of that move, with median daily quote volume of at least $1 million. Two definitions of "move" are reported. The formation-return screen uses the return from onset to decision. The onset z-score screen uses how unusual the onset-day return was against that token's own prior 21 days. The second screen is the one in the main table, and it was chosen after other results existed.

**Rank.** For each laggard, passages with `published_at` at or before 23:59:59 UTC on the decision day are retrieved with BM25 and with cosine, and the ranks are fused with reciprocal rank fusion (constant 60). Search is exact. The candidate list for one decision is small, and an approximate index can drop the true neighbor. The prompt has an instruction, delimited evidence, the candidate list, and a JSON schema. It is zero-shot. The candidate's own return is not in the prompt. A quote must be an exact span of a retrieved passage and must name the asset. Otherwise the pick is dropped after one retry. The model may abstain. A schema failure is not recorded as an abstention. The trade fills at the next UTC daily open. The round trip costs 20 basis points.

**What was optimized, and what was not.** Prompt edits stop when the four fixtures pass: a supported pick, an abstention, a schema failure, and a citation that does not support the claim. Retrieval settings are the frozen top-8 and the fusion constant. No reward model, no preference pairs, no adapters. Clustering keeps one growing centroid array, which is what makes a window finish in about two minutes. Embeddings are computed once and reused.

**Models.** Llama 3.1 8B Instruct at Q5_K_M, and Mistral 7B Instruct v0.2 at Q4_K_M, through Ollama 0.40.21, temperature 0, context 16,384. No paid API. An 8B model in bf16 is about 16 GB of weights; the published run used the quantized Ollama weights so it fits a laptop.

## 5. Results

Eleven candidate events had enough laggards for a top 3 to differ from a random 3. Two reviewers accepted two: the 4 March 2024 meme-coin rally (`restaking-2024-03:108`, decision 7 March, entry 8 March) and the 6 November 2024 US-election tape (`ai-agents-2024-11:142`, decision 9 November, entry 10 November). The other nine are general market talk, buying advice, or paid presale copy.

### 5.1 Returns

Ordinary percent, net of 20 bp, equal weight. The CSVs store log returns; `notebooks/event_study.py` reprints both. "Random" is the mean of 200 draws of the same count from the same laggard pool.

Onset z-score screen, Llama:

| Event | Days | Picks | Llama | All laggards | Momentum | Random | BTC | Excess log vs random |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| March 2024 | 1 | PEPE, FLOKI, SOL | +32.8% | +24.5% | +10.6% | +23.2% | +1.9% | +0.075 |
| March 2024 | 7 | PEPE, FLOKI, SOL | +55.7% | +40.4% | +20.8% | +38.8% | +6.8% | +0.116 |
| March 2024 | 28 | PEPE, FLOKI, SOL | +24.2% | +14.8% | +5.2% | +14.7% | +2.5% | +0.079 |
| November 2024 | 1 | DOGE, XRP | +15.8% | +19.5% | +26.7% | +20.2% | +4.8% | −0.037 |
| November 2024 | 7 | DOGE, XRP | +83.1% | +61.9% | +42.9% | +58.6% | +18.2% | +0.143 |
| November 2024 | 28 | DOGE, XRP | +236.0% | +175.9% | +81.1% | +154.5% | +30.2% | +0.278 |

Mistral abstained on both events, so it has no portfolio. On the formation-return screen, March had no grounded Llama portfolio. November's Llama book was XRP and BTC, the same two names as the momentum baseline, so the two returns are identical (+4.8%, +59.0%, +197.7% at 1, 7, and 28 days) and the excess over momentum is zero.

Read against RQ1, the week and four-week books beat random laggards in both events, and the one-day book does not in November. That matches the hypothesis about the one-day horizon. It does not establish the hypothesis. The March laggard pool has four tokens and the November pool has three. Llama's portfolio leaves out one name each time (TRX in March, SHIB in November). Most of the return is the return of buying the laggard pool. The chart and the full baseline set are in `final_results/pilot_report.html`.

### 5.2 What the model said

Llama's March rank 1 is PEPE, score 0.9, with the reason that PEPE is named as a leading meme coin, citing the Reddit title "Pepe leads memecoin rally with blistering 118% surge over 48 hours." November's rank 1 is DOGE, tied to a Trump election victory, citing a headline that Dogecoin spiked 17% as results came in. Both quotes are real spans. One FLOKI quote that passed the automatic check ("Never ever trade (future) meme coins...") names the neighborhood and does not support a long. The check verifies the quote, not the argument.

### 5.3 Coherence filter (RQ2)

A separate call asks each model whether a candidate event is one narrative. Humans accepted 2 of 11. Keeping only events the model calls coherent:

| Screen | Kept | Precision | Recall | F1 |
| --- | ---: | ---: | ---: | ---: |
| No filter | 11 | 18.2% | 100% | 30.8% |
| Llama | 7 | 28.6% | 100% | 44.4% |
| Mistral | 4 | 50.0% | 100% | 66.7% |

Both models keep every event the humans accepted, and both still keep spam. Llama called both paid-presale events coherent. The filter is a ranking of attention, not a substitute for the two-reviewer gate. Exact labels can move with the runtime even at temperature 0. The comparison command is in the README.

### 5.4 Was it priced in? (RQ3)

A regression of forward returns on narrative momentum, with a control for the leaders' already-realized return, is not identified at two events. We do not report a coefficient. The descriptive comparison is enough to see the shape of the question. Into the decision, March leaders were up about 14% and the laggard pool about 5%. November leaders were up about 23% and the laggard pool about 17% (`pre_post_onset_z21.csv`). After entry, the laggard pools returned more than the leaders at 7 and 28 days in both events. The move was not finished in the names that had lagged. Llama's extra return over that pool is the one token it dropped, which is a weaker claim than "the model found the unpriced beneficiary."

### 5.5 Error taxonomy

1. The book is almost the laggard pool. One dropped token does most of the work.
2. November loses at one day, to the pool and to momentum.
3. Mistral abstains on both accepted events and, in November, gives no reason. Abstention is allowed. It leaves nothing to score.
4. On the formation screen, Llama copies the momentum names.
5. A weak but literal citation passes the grounding check.
6. The coherence filter keeps presale spam.
7. The original full prompts were not archived. A later CPU run rebuilt the evidence and reproduced PEPE → FLOKI → SOL, DOGE → XRP, and XRP → BTC. Exact agreement still depends on the runtime.

Constraint checks that do pass, and are tested: no passage after the decision timestamp, the fill is the next open, a schema failure is not stored as an abstention, and a quote that is not in the evidence is rejected.

## 6. Limitations

Two events cannot support a claim about expected return. Intervals are descriptive. Events overlap in calendar time, so the right unit is the event, not a stacked Sharpe ratio. The volume universe drops tokens that matter to the narrative and never listed a Binance USDT pair. Social coverage is Reddit titles and news titles. X is a handful of archived accounts. Farcaster is held out. The onset z-score screen was chosen after other outputs were seen. Both screens are reported for that reason. The primary model is Llama 3.1 8B. Mistral is a comparison, and its abstention is the comparison.

## References

Glasserman, P. and Lin, C. (2023). Assessing look-ahead bias in stock return predictions generated by GPT sentiment analysis. arXiv:2309.17322.

Grootendorst, M. (2022). BERTopic: Neural topic modeling with a class-based TF-IDF procedure. arXiv:2203.05794.

Kwon, W. et al. (2023). Efficient memory management for large language model serving with PagedAttention. Proceedings of SOSP.

Lopez-Lira, A. and Tang, Y. (2023). Can ChatGPT forecast stock price movements? Return predictability and large language models. arXiv:2304.07619.

Sarkar, S. and Vafa, K. (2024). Lookahead bias in pretrained language models. SSRN 4754678.

Shiller, R. (2017). Narrative economics. American Economic Review, 107(4), 967–1004.

Wu, S. et al. (2023). BloombergGPT: A large language model for finance. arXiv:2303.17564.

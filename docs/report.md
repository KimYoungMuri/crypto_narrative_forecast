# Report

The submission draft is [final_report.md](final_report.md). Open [final_report.html](final_report.html) in a browser and print to PDF for Canvas. The section map below is how that draft covers the 15% report rubric.

Due Dec 15 with the repo. Professional tone, citations, and figures of the event-study table.

## Format (1%)

Sections in this order: question, related work, data, method, results, limitations. Every table names the definitions hash from `python -m narrative.cli hash-definitions`.

## Literature (4%)

- Shiller, Narrative Economics, AER 2017.
- Grootendorst, BERTopic, arXiv:2203.05794. Used only as a labeled-sample baseline. Say why a full-sample `topics_over_time` fit leaks.
- Lopez-Lira and Tang, arXiv:2304.07619. One-asset headlines. This project is the cross-section inside a narrative.
- Glasserman and Lin, arXiv:2309.17322. Anonymization ablation.
- Sarkar and Vafa, SSRN 4754678. Masking and "ignore the future" prompts do not remove look-ahead. The claim uses Llama 3.1 8B, cutoff December 2023.
- Wu et al., BloombergGPT, arXiv:2303.17564. Domain pretraining is the alternative this project does not run.
- Kwon et al., PagedAttention / vLLM. The serving runtime.
- Lecture 4's retrieval distinction: BM25 for identifiers, dense retrieval for paraphrases, exact search on this corpus, reciprocal rank fusion.

## Methodology (5%)

- Data: Binance daily klines, CoinGecko identity and point-in-time market cap, GDELT, Arctic Shift, GitHub releases. Record which pulls failed.
- Universe: top 200 by market cap as of the decision date. If the history is missing, say so and use the volume-rank fallback. Never use today's FDV.
- Event rule, leaders, laggards, liquidity, and the 20 bps cost, copied from the frozen config.
- Architecture: discover, score, retrieve, rank. Stage-2 scores are arithmetic and a frozen sentiment encoder, not the ranker.
- Optimization, without a weight update: the prompt stops when the four fixtures pass (supported pick, abstention, schema failure, unsupported citation). Retrieval settings are the frozen top-k and RRF constant. No reward model, no preference pairs, no adapters.
- Serving memory: 8B bf16 weights are about 16 GB. One 24 GB GPU, context capped near 16k, one model resident.

## Results (4%)

- Pilot table: excess return at 1, 7, and 28 days, constraint micro and macro pass rates, grounding rate.
- RQ3 coefficients with HC1 standard errors, labeled descriptive until 30 events. "Priced in" is whether attention and novelty shrink once the leaders' t0-to-td return is included.
- Ablations when they exist: retrieval off, context sources removed, anonymized versus named, before versus after each model's cutoff.
- Case studies and the error taxonomy. Limitations: small N, overlapping events, survivorship if the volume fallback is used, social-data gaps.

## Writing (1%)

Name the primary cell before the grid. The grid is exploratory.

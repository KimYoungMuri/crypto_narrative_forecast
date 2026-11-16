# Pilot corpus: what was collected (2026-11-15)

Windows (from `configs/sources.yaml`): restaking, 2024-01-31 to 2024-04-03; AI agents, 2024-10-01 to 2024-12-03. Each covers the March or November window, its 30-day baseline, and the 3-day decision lag. That is 128 days in total.

| Source | Documents | Days | Notes |
|---|---|---|---|
| Reddit (Arctic Shift), 12 subreddits | 121,632 | 128 of 128 for every subreddit | Full days, no 100-post cap. r/CryptoCurrency alone is 49,775 posts (about 330–640 a day). |
| GDELT GKG crypto news | 114,055 | 128 of 128, no missing 15-minute slots | Out of about 80k–180k articles per day across all of GDELT. 48 rows have no page title. The first pass, with general crypto words only, kept 98,422; see the filter note below. |
| GitHub releases | 41,751 in the corpus (all dates); 1,516 in the restaking window, 1,300 in the AI-agents window | Not daily | 315 tokens (the volume top 200 on any day of either window, plus VIRTUAL, less three no longer on CoinGecko). 243 have a repo link and 174 have at least one release. Aave, Uniswap, Pendle, ether.fi, Virtuals and Ethena publish no GitHub releases, so they have no rows here. Every release keeps its own `published_at`, so retrieval drops anything after the decision date. |
| Universe | 200 tokens per day, 2023-12-01 to 2026-09-30 | 1,035 days | 632 Binance USDT pairs had bars. 561 distinct tokens entered the top 200 at least once. |

Reddit posts by subreddit: CryptoCurrency 49,775; CryptoMoonShots 15,518; solana 14,482; ethtrader 13,878; CryptoMarkets 13,008; ethereum 6,051; SatoshiStreetBets 2,672; altcoin 2,074; defi 1,581; CryptoTechnology 1,385; ethstaker 631; ethfinance 577.

## Universe check

| Date | Notable ranks (volume rule) |
|---|---|
| 2024-03-01 | ETH 2, FET 46, LDO 50, PENDLE 52. EIGEN, ETHFI, REZ and VIRTUAL were not yet listed on Binance. |
| 2024-11-01 | ETH 2, TAO 14, FET 18, EIGEN 20, PENDLE 41, ETHFI 45, LDO 82, REZ 112 |
| 2026-09-01 | ETH 2, TAO 25, FET 31, ETHFI 63, VIRTUAL 76, LDO 77, PENDLE 109, EIGEN 132 |

AI16Z and GOAT never had a Binance USDT pair, so they cannot be candidates under this rule, even though they were AI-agent leaders in November 2024. This is the cost of the volume fallback. Record it in the report's limitations.

## Do the pilot themes show up?

This is a keyword count from `configs/x_probe_terms.yaml`, with a crypto-context check for AI agents. It is a data sanity check, not the frozen cluster-and-spike rule. The 3σ test below uses `discover.spike_mask` on the daily theme counts, summed across Reddit and GDELT.

- **Restaking:** 451 mentions in the window (Reddit 249, news 202), a median of 5 per day. The peak was 30 on 2024-02-22. Counts per 7 days from 2024-01-31 were 49, 32, 50, **66** (Feb 21–27), 54, 27, 62, 37, 51, then 23 in the last two days. No day in March clears 3σ over its prior 30 days; the only flagged day is 2024-04-03. The restaking narrative was already loud from early February (EigenLayer points, and ether.fi before its token launched on 2024-03-18), so a March onset will not register against a February baseline. The team should look at this before accepting `window-2024-03`.
- **AI agents:** 176 mentions in the window (Reddit 132, news 44), a median of 2 per day. It ramps from mid-October: per 7 days from 2024-10-01, 2, 4, 9, 27, 18, 22, 28, 25, 35. Days flagged at 3σ: 2024-11-07, 2024-11-14 and 2024-11-19.

Per-day counts by source are in `data/processed/corpus/coverage_by_day.csv`.

## Data quality notes

- **News aggregators and auto-generated sites.** biztoc.com, an aggregator, is 25,239 of the 114,055 GDELT rows (22%). modernreaders.com and wkrb13.com publish templated price updates (for example "Kelp DAO Restaked ETH Price Hits $2,782.50…"). They inflate counts and lower source entropy. Whether to add a domain denylist is a team decision. No filter is applied yet.
- **Time stamps.** GDELT time is the 15-minute crawl batch, which is never earlier than publication. Reddit uses `created_utc`.
- **Not collected.** Engagement counts, current scores, and READMEs. Each would leak information from after the decision date.
- **Fetch log.** Every day is recorded `ok` or `error` in `data/processed/fetch_log_sources.jsonl`. Earlier errors (Arctic Shift 422s, a network drop, one GDELT CSV with a stray carriage return) were refetched until every day was `ok`.

## Checks on the fixes (2026-11-15)

- **News filter.** A hand check of 2024-03-11 showed the general crypto words missed about one crypto article in five, nearly all stories naming a single token, and that "airdrop" matched Gaza aid stories. The filter now also takes token names and tickers (`configs/gdelt_terms.yaml`), and every day was fetched again. It added 19,194 articles and dropped 3,302. In a sample of 25 added titles, 23 were crypto; the two that were not came from the name "Neo", which was then removed (259 rows). Most of the additions are templated price updates from the sites named above. Recall of the new filter was not measured again against a hand count.
- **Token to CoinGecko matching.** The first pass picked the largest coin with the same ticker and got at least 15 tokens wrong (LIT, ONE, TON, OM and others). Of the 315 tokens, 235 now come from CoinGecko's table of Binance pairs, 12 from hand overrides, and 68 are still market-cap guesses that were read once by eye and looked right.
- **Reddit.** 52% of post bodies are "[removed]" or "[deleted]" and 26% are empty; titles are intact. No subreddit has an abnormally thin day. A cross-check against a second archive (PullPush) could not be run: it returned errors on every attempt. Completeness beyond Arctic Shift's own record is therefore unverified.
- **Fit with the pipeline.** `scripts/pipeline_check.py` ran `discover_events` and `retrieve` with the frozen settings on a 16,677-document slice of the restaking window (news every 10th row, 7 subreddits, all GitHub), with the 193 tokens in the universe on 2024-04-03 as aliases. It returned 11 events, and 8 passages for "liquid restaking points" at a 2024-03-15 decision, the latest dated 2024-03-13. Two things for the owner of `discover.py`: three of the 11 events have a spike count of 1 from a single document (a day with one post after 30 empty days passes the rule), and the greedy clustering restacks every centroid on each step, so it will not finish on the full 277,000-document corpus as written.
- **Not fixed.** Market caps for 2024 (the volume rule stands). AI16Z and GOAT are outside the universe. Reddit and news cover only the two pilot windows.

# Pilot corpus: what was collected (2026-11-17)

Windows (from `configs/sources.yaml`): restaking, 2024-01-31 to 2024-04-03; AI agents, 2024-10-01 to 2024-12-03. Each covers the March or November window, its 30-day baseline, and the 3-day decision lag. That is 128 days in total.

`data/raw/` holds everything fetched. `scripts/build_corpus.py` applies the cleaning rules in `narrative.sources.clean` and writes `data/processed/corpus/docs.parquet`. Both counts are below; `cleaning_report.csv` has the count per rule.

| Source | Fetched | In the corpus | Days | Notes |
|---|---|---|---|---|
| Reddit (Arctic Shift), 12 subreddits | 121,632 | 89,734 | 128 of 128 for every subreddit | Full days, no 100-post cap. 52% of bodies are "[removed]" or "[deleted]" and 26% are empty, so for most posts the title is the text. |
| GDELT GKG crypto news | 109,027 | 83,319 | 128 of 128, no missing 15-minute slots | Titles only. Out of about 80k–180k articles per day across all of GDELT. |
| GitHub releases | 41,751 | 41,751 (all dates); 1,516 in the restaking window, 1,300 in the AI-agents window | Not daily | 315 tokens (the volume top 200 on any day of either window, plus VIRTUAL, less three no longer on CoinGecko). 243 have a repo link and 174 have at least one release. Aave, Uniswap, Pendle, ether.fi, Virtuals and Ethena publish no GitHub releases, so they have no rows. 20% of releases have no body. |
| X, archived tweets | 2,795 | not merged | AI-agents window only | All nine accounts, from the Internet Archive: truth_terminal 581, aixbt_agent 555, shawmakesmagic 526, pendle_fi 286, RenzoProtocol 275, ether_fi 189, ai16zdao 177, eigenlayer 122, virtuals_io 84. The three largest were capped at 600 requests each, which stops them early: truth_terminal covers Oct 1–13, shawmakesmagic Oct 1–20, aixbt_agent Nov 2–15. Account timelines, so evidence text only, not used in discovery. See `docs/x_data_feasibility.md`. |
| Farcaster | 1,344,451 crypto casts | 533,986, in its own file | 128 of 128 | Not merged into `docs.parquet` by default. See below. |
| Universe | 200 tokens per day, 2023-12-01 to 2026-09-30 | | 1,035 days | 632 Binance USDT pairs had bars. 561 distinct tokens entered the top 200 at least once. |

`docs.parquet` has 215,380 documents.

Reddit posts fetched, by subreddit: CryptoCurrency 49,775; CryptoMoonShots 15,518; solana 14,482; ethtrader 13,878; CryptoMarkets 13,008; ethereum 6,051; SatoshiStreetBets 2,672; altcoin 2,074; defi 1,581; CryptoTechnology 1,385; ethstaker 631; ethfinance 577.

## What cleaning removes

| Rule | What it catches | Reddit | News | Farcaster | Tweets |
|---|---|---|---|---|---|
| `farcaster_reply` | Replies, as Reddit is collected without comments | | | 506,482 | |
| `too_short` | Under 20 letters once links, mentions and "[removed]" are taken out | 25,495 | 875 | 93,668 | 255 |
| `price_bot` | Generated price lines ("Zilliqa Price Tops $0.02 on Exchanges (ZIL)") | | 22,016 | | |
| `promo` | Tip and giveaway mechanics ("like and recast", "500 $DEGEN") | | | 34,124 | |
| `not_english` | Under 90% of letters are A–Z; the frozen embedder is English | 440 | 85 | 31,081 | 1 |
| `duplicate` | The same text again from the same site or subreddit, or anywhere on Farcaster; the earliest copy stays | 5,963 | 2,732 | 145,110 | 40 |

Every rule reads only the document's own text. A row is counted under the first rule that caught it.

Read by eye after cleaning: 40 of 40 random Reddit posts were about crypto, and about 47 of 50 news titles. What cleaning does not catch is fluent spam: coin shilling on Reddit (r/CryptoMoonShots is mostly that) and machine-written filler on Farcaster.

## Farcaster

The public dump has 28.4 million casts inside the two windows. The crypto filter keeps 1.34 million, and cleaning leaves 533,986 top-level casts: 177,499 from 38,383 authors in the restaking window and 356,487 from 43,879 authors in the AI-agents window. Text that mentions restaking: 1,739 and 1,615. Text that mentions AI agents: 146 and 3,107.

It is kept in `data/processed/corpus/farcaster.parquet` and left out of `docs.parquet` unless `build_corpus.py --with farcaster` is given, for two reasons. It is more than twice the size of every other source together, so it would decide every cluster. And of 40 cleaned casts read by eye, about half were generic machine-written posts ("Exciting times ahead! Cryptocurrency is reshaping finance as we know it."), which no text rule here removes. It is usable as a volume series for a named term, with `data/raw/farcaster/counts/` as the denominator. It should not go into discovery without an author-level filter.

## Universe check

| Date | Notable ranks (volume rule) |
|---|---|
| 2024-03-01 | ETH 2, FET 46, LDO 50, PENDLE 52. EIGEN, ETHFI, REZ and VIRTUAL were not yet listed on Binance. |
| 2024-11-01 | ETH 2, TAO 14, FET 18, EIGEN 20, PENDLE 41, ETHFI 45, LDO 82, REZ 112 |
| 2026-09-01 | ETH 2, TAO 25, FET 31, ETHFI 63, VIRTUAL 76, LDO 77, PENDLE 109, EIGEN 132 |

AI16Z and GOAT never had a Binance USDT pair, so they cannot be candidates under this rule, even though they were AI-agent leaders in November 2024. This is the cost of the volume fallback. Record it in the report's limitations.

## Do the pilot themes show up?

This is a keyword count from `configs/x_probe_terms.yaml` on the cleaned corpus, with a crypto-context check for AI agents. It is a data sanity check, not the frozen cluster-and-spike rule. The 3σ test uses `discover.spike_mask` on the daily theme counts, summed across Reddit and news.

- **Restaking:** 397 mentions in the window (Reddit 233, news 164), a median of 4.5 per day. The peak was 28 on 2024-02-22. Counts per 7 days from 2024-01-31 were 47, 32, 44, **62** (Feb 21–27), 52, 27, 58, 22, 37, then 16 in the last two days. No day clears 3σ over its prior 30 days. The restaking narrative was already loud from early February (EigenLayer points, and ether.fi before its token launched on 2024-03-18), so a March onset does not register against a February baseline. The team should look at this before accepting `window-2024-03`.
- **AI agents:** 165 mentions in the window (Reddit 122, news 43), a median of 2 per day. It ramps from mid-October: per 7 days from 2024-10-01, 2, 3, 9, 25, 18, 20, 24, 25, 34. One day clears 3σ: 2024-11-19.

Before cleaning, the same test flagged 2024-04-03 for restaking and 2024-11-07, 11-14 and 11-19 for AI agents. Three of those four flags do not survive the removal of duplicates, generated price lines and false matches.

Per-day counts by source are in `data/processed/corpus/coverage_by_day.csv`.

## Checks on the fixes

- **News filter.** A hand check of 2024-03-11 showed the general crypto words missed about one crypto article in five, nearly all stories naming a single token. The filter now also takes token names and tickers (`configs/gdelt_terms.yaml`), and every day was fetched again. A second read then found everyday words slipping through: "ripples", "untethered", "crippled", "player 2" (matching "layer 2"), the band Sleep Token, Samsung DeX, people named Satoshi. Those words now need a capital letter or a market word beside them, which removed 5,028 rows. Of 50 removed titles read by eye, about 6 were real crypto stories, so the rule costs roughly 600 real rows to remove roughly 4,400 false ones. Recall against a fresh hand count was not measured again.
- **Token to CoinGecko matching.** The first pass picked the largest coin with the same ticker and got at least 15 tokens wrong (LIT, ONE, TON, OM and others). Of the 315 tokens, 235 now come from CoinGecko's table of Binance pairs, 12 from hand overrides, and 68 are still market-cap guesses that were read once by eye and looked right.
- **Reddit.** No subreddit has an abnormally thin day. A cross-check against a second archive (PullPush) could not be run: it returned errors on every attempt. Completeness beyond Arctic Shift's own record is therefore unverified.
- **Fit with the pipeline.** `scripts/pipeline_check.py` ran `discover_events` and `retrieve` with the frozen settings on a 12,489-document slice of the restaking window (news every 10th row, 7 subreddits, all GitHub), with the 193 tokens in the universe on 2024-04-03 as aliases. It returned 10 events, and 8 passages for "liquid restaking points" at a 2024-03-15 decision, the latest dated 2024-03-13. Two things for the owner of `discover.py`: one of the 10 events has a spike count of 1 from a single document (a day with one post after 30 empty days passes the rule), and the greedy clustering restacks every centroid on each step, so it will not finish on the full 215,000-document corpus as written.
- **Not fixed.** Market caps for 2024 (the volume rule stands). AI16Z and GOAT are outside the universe. Reddit and news cover only the two pilot windows.

## Other notes

- **One aggregator.** biztoc.com is 23,566 of the 83,319 cleaned news rows (28%). It republishes other sites' headlines. No domain rule is applied; that is a team decision.
- **Time stamps.** GDELT time is the 15-minute crawl batch, which is never earlier than publication. Reddit uses `created_utc`. Farcaster and tweet times are exact to the second.
- **Not collected.** Engagement counts, current scores, and READMEs. Each would leak information from after the decision date.
- **Fetch log.** Every day or item is recorded `ok`, `partial` or `error` in `data/processed/fetch_log_sources.jsonl`. Earlier errors (Arctic Shift 422s, a network drop, one GDELT CSV with a stray carriage return, two Farcaster row groups) were refetched until `ok`. The four tweet accounts are `partial`: 2 to 7 tweets each failed to download.

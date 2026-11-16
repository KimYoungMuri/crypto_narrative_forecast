# X/Twitter historical data: feasibility experiment

Run 2026-11-10 on branch `x-data-feasibility`. Every number below was observed in this run, with nothing projected. Where a number is an extrapolation, it says so.

## Bottom line

**No-go for a dataset-only X source that covers 2024–2026.** No free dataset gives one continuous collection process for any 30-day baseline before either pilot window.

- **Restaking, March 2024: no usable X source.** The only daily series is a general-topic backfill of about 5.5k posts/day in `gk4u/x_dataset_104`, with 0–2 crypto restaking posts per day. That is far too thin for a 3σ spike rule, and only marginal for RAG.
- **AI agents, November 2024: partial, from two sources that do not overlap.** Exorde covers 14 Nov to 11 Dec 2024 well, with real tweet URLs and IDs, and timestamps exact to the second. Bittensor SN13 covers 19 Oct to 7 Nov 2024 densely, but with day-only dates and no URLs. 8–13 Nov is a gap. Joining the two breaks the baseline: each changes collection volume for its own reasons.
- **2025 onward:** SN13 miner dumps are dense from Dec 2024 to Jul 2025 and stop after 12 Sep 2025. Nothing free with volume covers Oct 2025 to Sep 2026.
- **Recommendation: hybrid.** Use Exorde, plus the `financial-tweets-crypto` panel, as RAG evidence where they cover. Do not detect spikes from X datasets. Use the existing Reddit (Arctic Shift), GDELT and GitHub sources, which have one collector each over time, for discovery. If X volume is required, the only route that can fill the baselines is a historical search API (TwitterAPI.io), and only with an approved budget. See the costs below.

## Ranked sources

| Rank | Source | Pilot coverage, observed | Text / URL / ID / author / timestamp | Spike detection | RAG | Access, licence, cost |
|---|---|---|---|---|---|---|
| 1 | [Exorde one-month 2024](https://huggingface.co/datasets/Exorde/exorde-social-media-one-month-2024) | 14 Nov 00:00 to 11 Dec 10:01 2024, 269.4M rows (exact, from Parquet footers), about 10M/day, 53–60% X. **No restaking window, no AI-agent baseline.** | Yes / real `x.com/.../status/ID` / yes / SHA-1 author hash plus handle from the URL / second precision. Matches the tweet-ID snowflake on 5,293 of 5,293 posts. | Inside 14 Nov–11 Dec only. A 30-day baseline is impossible because the data starts on 14 Nov. | **Yes** | Public, MIT. 68.5 GB total, about 82 MB per shard for the text, URL, date, author and language columns. |
| 2 | [StephanAkkerman/financial-tweets-crypto](https://huggingface.co/datasets/StephanAkkerman/financial-tweets-crypto) | 104k tweets, 27 Dec 2021 to 21 Oct 2026, from about 30–75 fintwit accounts. Feb 15–Mar 31 2024: 275 posts on 10 days, 0 restaking. Oct 15–Nov 30 2024: 5,401 posts on 47 days, 91 AI-agent. Missing: Jan 2024, most of Mar 2024, Dec 2025–Mar 2026. | Yes / yes / yes / handle on part of the data / second precision, matches the snowflake (max 0.98 s) | No. A curated panel whose accounts change. | **Yes**, high signal | Public, MIT, 80 MB |
| 3 | Bittensor SN13 miner dumps (671 `*/x_dataset_*` repos; 392 have parsable stats). Probed: `chz1001/x_dataset_118`, `suul999922/x_dataset_71`, `suul999922/x_dataset_test`, `kimbuja/x_dataset_49` | 10–12 Oct and 19 Oct–7 Nov 2024 dense (7–36M rows/day). 8–18 Nov only about 100–260 rows/day. Dense again Dec 2024–Jul 2025. Ends 12 Sep 2025. | Text yes / **URL and username are encrypted by the miner** / no tweet ID / no author / **day precision only** | No. Volume follows miner effort: crypto share per million rows swung from 0.06% to 0.61% day to day. | Weak: no citation URL, day-only dates | Public, MIT plus X terms. 40–1,400 GB per repo; text plus date about 80 MB per million rows. |
| 4 | `gk4u/x_dataset_104` backfill chunks | Every day from Dec 2023 to Nov 2024, about 3–30k rows/day, general topics. Mar 2024: 174,624 rows, 4,035 crypto, **12 usable restaking**. Two overlapping backfill streams (32% duplicates). | Same as SN13 | No | Marginal | Same as SN13 |
| 5 | [arrmlet/x_dataset_155](https://huggingface.co/datasets/arrmlet/x_dataset_155) and siblings `_218`, `_44`, `_36`, `_1234` | 34k rows, 8 Mar–28 Oct 2024. **March 2024: 39 rows** (siblings: about 650). Nothing after 2 Nov 2024. 1 restaking hit in March. | SN13 layout: encrypted URL and user, day dates, hashtag-driven (`#bitcoin` 18%) | No | No | Public, 16 MB |
| — | Kaggle, Zenodo, academic archives | Nothing found with 2024–2026 X crypto text. Kaggle crypto tweet sets end in 2023. The Zenodo hits are 2021–2023, or a 2025–26 sentiment snapshot without tweets. | — | — | — | — |
| — | Internet Archive Twitter Stream Grab | Frozen, ends in early 2023 | — | No | No | — |
| — | Nitter RSS | Current posts only, mostly dead instances, no historical archive | — | No | Current only | Not used |
| fallback | [TwitterAPI.io](https://twitterapi.io/pricing) advanced search | `since_time:`/`until_time:` UNIX operators; up to 20 tweets per page. Whether results reach back to 2024 is **not confirmed**: no call was made. | Full tweet objects | Possible, if search recall is complete | Yes | $0.15 per 1k tweets, minimum $0.00015 per call. Free credit of up to $1 at signup. **Not used, needs your budget.** |

## Observed counts, pilot windows

"Usable" means the post matches a narrative term in its own text (never in a dataset label), has crypto context (a token from the point-in-time top-200 list or a crypto word or cashtag), is not cashtag spam (five or more cashtags), and is unique by tweet ID or by text on the same day.

| Window | Source | Days with data | Rows read | Crypto rows | Usable restaking | Usable AI agents |
|---|---|---|---|---|---|---|
| Restaking baseline, 14 Feb–14 Mar 2024 | gk4u backfill | 30/30 | 164,276 (all) | 3,580 | 13 | 3 |
| Restaking window, Mar 2024 | gk4u backfill | 31/31 | 174,624 (all) | 4,035 | 12 | 11 |
| Restaking window, Mar 2024 | arrmlet x155 | 24/31 | 39 (all) | — | 1 (raw) | 0 |
| Restaking window, Mar 2024 | financial-tweets-crypto | 4/31 | 147 (all) | — | 0 | 0 |
| AI baseline, 2–31 Oct 2024 | SN13, 1 row group per sampled day | 8 sampled of 15 present | 7,346,089 | 19,644 | 47 | 125 |
| AI window, Nov 2024 | SN13 (1–7 Nov) | 4 sampled | 4,000,000 | 15,135 | 31 | 64 |
| AI window, Nov 2024 | Exorde (14–30 Nov) | 17/17, one shard per day | 8,455,903 (X: 5,152,423) | 242,729 | 204 | 1,165 |
| 1–10 Dec 2024 | Exorde | 10/10, one shard per day | 4,961,877 | 134,463 | 101 | 837 |

The Exorde per-day sample is the shard nearest 14:00 UTC, about 4.5 hours of posts and 4.4–6.2% of that day's rows. It held 42–109 usable AI-agent posts per day and 3–19 restaking posts. Scaling by the sampled fraction gives roughly 1–2k crypto AI-agent posts/day across the full dataset. That is an extrapolation from one time slot per day, not a count. Full per-day tables are in `docs/x_data_feasibility/*_per_day.csv`.

## Verified records

Exorde. The URL, the dataset timestamp and the time decoded from the tweet ID all agree:

| timestamp (UTC) | source_url | terms |
|---|---|---|
| 2024-11-14 18:06:51 | https://x.com/soubhik_deb/status/1857123042490716599 | eigenlayer (Infura DIN launching as an AVS) |
| 2024-12-03 17:00:02 | https://x.com/arpaofficial/status/1863991594606879041 | eigenlayer (new operator partner) |
| 2024-11-15 17:23:28 | https://x.com/moonprincessann/status/1857474513241321702 | restaking (explainer) |
| 2024-11-14 17:24:32 | https://x.com/MELcryptodrops/status/1857112392821289324 | truth terminal, $GAIA |
| 2024-12-07 17:17:30 | https://x.com/max_child_/status/1865445542815252837 | ai agent, agent tokens |

SN13 rows can only be cited by dataset, file and row group. Example: `suul999922/x_dataset_test` on 2024-10-28, "...building a bitcoin restaking platform on @babylonlabs_io". The date is day precision and there is no URL.

## Quality findings

- **Timestamps.** Exorde `date` is the tweet creation time: equal to the snowflake time to the second on 5,293 of 5,293 matched posts. financial-tweets-crypto also matches (max 0.98 s). SN13 has only a day string with no provenance. `to_chunks` publishes a day-precision post at 23:59:59 of its day, so it can never appear earlier than it existed.
- **Topic labels are unreliable.** In x155, 7 posts carry an eigen/restaking hashtag label, while text matching finds 121 raw restaking posts. In Exorde, 36% of "AI agent" text hits are not about crypto (jobs, enterprise AI). The crypto-context filter is required.
- **Term collisions found in real data.** `karak` matched the Pakistani district Karak and the Turkish place name Karaköprü (the second was fixed with Unicode word boundaries). `symbiotic` and `renzo` also appear in non-crypto text. `restake` also picks up ordinary validator staking ($SHIDO). Treat these as weak terms.
- **Bots and spam.** 20% of Exorde narrative hits were cashtag-stuffed shill posts (five or more cashtags). The top 10 authors are 4.1% of usable posts (1,882 distinct authors). Exact copy-paste duplicates are under 1% once tweet IDs are unique.
- **Duplicates across sources.** SN13 repos from one miner overlap (`suul999922/x_dataset_test` and `_71` both hold 27–31 Oct). The two gk4u backfill streams overlap, giving 32% duplicates. Exorde's December week-1 dataset repeats days from the one-month set.
- **Point-in-time universe.** CoinMarketCap snapshots for 2024-02-15 and 2024-10-15 (the day before each baseline) do not contain EIGEN, ETHFI, REZ, VIRTUAL or AI16Z. EIGEN entered by Oct 2024, at rank 105. Narrative leaders often join the top 200 during the event, so discovery has to run on text, not on a top-200 filter.
- **Engagement counts.** Not kept. financial-tweets-crypto's like and view counts are measured at collection time and would leak later data into earlier days.

## Can the 30-day baseline be rebuilt?

No, not from one source for either pilot.

- Restaking (onset in March 2024, baseline from mid-February): only the gk4u general-topic backfill, at 0–2 relevant posts per day.
- AI agents (window starts 1 Nov 2024, baseline 2–31 Oct): SN13 has 10–12 Oct and 19–31 Oct. Exorde starts on 14 Nov, so an Exorde-only spike test can begin around 14 Dec 2024 at the earliest. That is after the AI-agent run had peaked.

Mixing collectors produces fake spikes: SN13's combined daily total across miners jumps from 6.8M to 35.9M rows between 21 and 28 Oct because of collection effort, not narrative. If X volume is used at all, use each collector's share of posts (narrative posts divided by rows read that day), and never across a seam between collectors.

## Where to fill the gaps

| Period | Gap | Fill with |
|---|---|---|
| Dec 2023–Oct 2024 | No volume-grade X data | Reddit (Arctic Shift, already in `fetch_pilot`), GDELT, Farcaster dump (ends 3 Oct 2025). financial-tweets-crypto for RAG. |
| 8–13 Nov 2024 | Between SN13 and Exorde | Same as above |
| Dec 2024–Jul 2025 | SN13 dense but day-only, no URLs | SN13 for discovery text inside one miner's stretch only; RAG citations from financial-tweets-crypto |
| Oct 2025–Sep 2026 | No free X dataset found | financial-tweets-crypto (Apr 2026 onward has about 70 accounts); a paid API if approved |

Estimated API cost, if approved. These are assumptions, not measurements: 2–5k narrative-query tweets per day across about 20 theme queries, over 33 months (about 1,000 days), at $0.15 per 1k gives roughly $300–750 for the narrative queries alone, before universe-wide token queries. A one-week pilot (about 35k tweets) is about $5. Recall of their 2024 search is unverified and should be the first paid test.

## Cost of this run

- Network: about 5.8 GB. That breaks down as footer indexes 168 MB, timestamp-only histograms about 100 MB, Exorde shards about 2.4 GB (including two runs I restarted), SN13 0.79 GB, gk4u backfill 0.56 GB, small datasets 37 MB, and 1.7 GB of oversized SN13 `stats.json` files downloaded by mistake early on and then deleted. No full dataset was downloaded except the 16 MB x155 and the 80 MB financial-tweets-crypto.
- Disk kept: 44 MB in `~/dev/crypto_x_data_research`.
- Paid API calls: none.

## Code

`src/narrative/xdata/`:
- `remote.py` reads Parquet over HTTP range requests, with a hard byte budget and parallel column-chunk prefetch.
- `index.py` builds a footer-only index: rows and time range per row group, pinned to the dataset commit.
- `sample.py` reads chosen row groups, keeps only X status URLs (Exorde), pre-filters with vectorized Polars, then applies the exact Python patterns.
- `match.py` holds the narrative terms (`configs/x_probe_terms.yaml`), the point-in-time token linker, and the quality flags.
- `normalize.py` defines the post schema, extracts tweet IDs from URLs, decodes snowflake times, handles dedupe, and adapts posts to the `retrieve.py` chunk shape.

`scripts/x_feasibility/` holds `build_indexes.py`, `daily_histogram.py`, `sample_rowgroups.py` and `summarize.py`. Tests are in `tests/test_xdata.py` (offline).

```bash
python scripts/x_feasibility/build_indexes.py --out OUT/indexes --budget-mb 400
python scripts/x_feasibility/sample_rowgroups.py --family exorde --index OUT/indexes/index__Exorde__exorde-social-media-one-month-2024.parquet \
  --universe cmc_20241015.json --start 2024-11-14 --end 2024-12-11 --hour 14 --out OUT/exorde_sample --budget-mb 2400
python scripts/x_feasibility/summarize.py --sample OUT/exorde_sample --universe cmc_20241015.json --index OUT/indexes/index__Exorde__exorde-social-media-one-month-2024.parquet
```

Temporary post schema (`normalize.POST_SCHEMA`): `post_id` (`x:<tweet_id>`, or a dataset-scoped hash when there is no ID), `platform`, `tweet_id`, `source_url` (real status URLs only), `author_handle`, `author_ref`, `text`, `timestamp` (UTC, the name `discover_events` expects), `timestamp_precision` (`second` or `day`), `snowflake_time`, `lang`, `dataset`, `dataset_revision` (commit SHA), `dataset_file`, `dataset_row_group`, `text_hash`, `narratives`, `matched_terms`, `coin_ids`, `ingested_at`. No engagement fields.

The point-in-time top 200 used for linking came from CoinMarketCap's public historical listing for 2024-02-15 and 2024-10-15 (one request each). It is a probe aid, not the frozen universe rule.

## Direct historical access: X search and TwitterAPI.io (run 2026-11-10)

### X Advanced Search in a signed-in browser

These were manual checks, not a crawl. Each search loaded one screen of results with no scrolling, and five individual post pages were opened.

| Search (Latest tab) | Genuine historical posts? | Dates and URLs | Notes |
|---|---|---|---|
| `eigenlayer since:2024-03-10 until:2024-03-12` | Yes | Exact `datetime` and `/user/status/<id>` | `until:` follows the **account's timezone**: results ran to 2024-03-13 03:45 UTC. That is a look-ahead trap. |
| `restaking since:2024-03-10 until:2024-03-12` | Yes (ether.fi, Renzo, "Restaking will be a very important narrative this season") | Yes | Same timezone shift |
| `eigenlayer since_time:1710165600 until_time:1710180000` (11 Mar 2024, 14–18 UTC) | Yes; at least 9 posts between 17:32 and 17:59 | Yes | UNIX operators are exact in UTC |
| `virtuals` 21 Nov 2024, 14:30–18:45 UTC | Yes; **8 posts in 4¼ hours** | Yes | Exorde holds `mirceabrs/status/1859632320086450359` (16:17 UTC, the text says "AI agent on Virtuals"). It still exists when opened, but **is not in the search results**. |
| `ai16z` 21 Nov 2024, 17:20–17:35 UTC | 3 posts | Yes | Exorde has 6 in that window. Only 1 overlaps. Of the Exorde posts not returned, 2 are **deleted** today (page not found) and 1 is a bot reply. |
| `"prediction market" crypto` 12 Aug 2026, 14–18 UTC | Yes (Polymarket etc.) | Yes | Tweet IDs 2087…; recent data is fine |

Conclusions:
- The search index reaches back to at least January 2024 with exact timestamps and real URLs.
- It is **not complete**. Latest search left out a live, matching post that Exorde captured. It cannot return deleted or suspended posts, so today's view under-counts exactly the shill and bot waves that move narrative volume. That is survivorship bias.
- X's terms forbid automated scraping of the site. The UI is fine for spot-checking RAG evidence and not usable as a collector.

### TwitterAPI.io

- **Endpoint:** `GET https://api.twitterapi.io/twitter/tweet/advanced_search`, header `X-API-Key`, params `query`, `queryType=Latest|Top`, `cursor`.
- **Paging:** up to 20 tweets per page, with `has_next_page` and `next_cursor`. Time windows use `since_time:`/`until_time:` (UNIX seconds). Their docs say `since:`/`until:` is not supported, and a blog post of theirs says it is.
- **Price:** $0.15 per 1,000 tweets returned, minimum $0.00015 per request (an empty page still costs). Signup credit is up to $1, no card, expires after 31 days; $0.10 if your IP has signed up within the last 30 days. QPS is "up to 1,000" on the top tier, and no free-tier limit is published.
- **Depth and completeness:** no published statement. Their own blog says cursors can loop on old data and advises slicing time into windows. It searches X's own index, so expect the same gaps as the UI: deleted posts and search filtering.
- **Tested here:** not tested. There are no credentials on this machine, and creating the account is for you to do. `scripts/x_feasibility/twitterapi_probe.py` is ready. It runs six windows: three overlap 21 Nov 2024 posts already held from Exorde (6 `ai16z`, 3 `virtuals`, 6 `eigenlayer` IDs), plus 11 Mar 2024, 15 Jan 2024 and 12 Aug 2026. It reports returned count, date range and recall against Exorde IDs. It refuses to run without `TWITTERAPI_IO_KEY` and a `--max-usd` cap. Expected cost is about $0.01–0.05, well inside the free credit.

Steps:
1. Sign up at twitterapi.io (no card) and copy the API key from the dashboard.
2. `export TWITTERAPI_IO_KEY=...`
3. `python scripts/x_feasibility/twitterapi_probe.py --max-usd 0.25 --exorde ~/dev/crypto_x_data_research/out/exorde_sample/normalized_posts.parquet --out ~/dev/crypto_x_data_research/out/twitterapi_probe`
4. Read `report.json`. Recall below 1 for Exorde IDs that still exist, or `first_created` later than the window, means the archive is incomplete.

### Cost to build an X corpus with the API

These are estimates, not measurements.
- Exorde's sampled rate gives about 1–2k crypto AI-agent posts/day at the November 2024 peak and about 200 restaking posts/day.
- Exorde alone sees about 250k crypto-context X posts/day (4.6% of its roughly 5.5M X posts/day). That is a lower bound for all of X.

| Collection | Tweets | Cost at $0.15/1k |
|---|---|---|
| Narrative term queries, Jan 2024–Sep 2026 (about 1,000 days × 2–5k/day) | 2–5M | **$300–750** |
| Same, plus Dec 2023 baselines | +0.1M | +$15 |
| Top-200 universe, every mention (≥250k/day × 1,000 days) | ≥250M | **≥$37,500**, not feasible |
| Universe, fixed one-hour slot per day (1/24) | ~10M | ~$1,600 |
| Forward collection, narrative queries every 15 min | ~3k/day | ~$0.45/day, ~$165/year |

### Overall answer

- **Historical corpus for the backtest:** buildable for narrative-term queries over Jan 2024–Sep 2026 at a few hundred dollars. Completeness is capped by X's search index: no deleted posts, filtered Latest results, unknown recall. Use within-query volume shares and treat the counts as a lower bound. Every timestamp and URL is exact, which is better than SN13 or the arrmlet dumps.
- **Universe-wide discovery from X:** not affordable at full volume. A fixed daily time slot is the only affordable design, and it carries the same survivorship bias.
- **Forward collection:** cheap, and it captures posts before they are deleted. It cannot fix the past.
- **Compared with what we have:** Exorde is the only source that keeps posts later deleted, with exact time and URL, but only for 14 Nov–11 Dec 2024. SN13 has volume but no URL and day-only dates. The API is the only route to the March 2024 restaking baseline.
- **Next step:** run the free-credit probe. If recall against live Exorde posts is at least 0.8 and January 2024 windows return data, ask for a budget of about $50 to backfill both pilot windows with their baselines (about 60 days × 2 narratives). Then decide on the rest.

## Free routes added to the corpus (2026-11-15)

**Archived tweets on the Wayback Machine.** The archive stores some tweets as X API v2 JSON under the tweet's own URL, stamped with the second it was posted (in the CDX index: mimetype `application/json`, no status code). A count of page captures alone misses them. For 14 accounts checked, the JSON copies exist for October–December 2024 and are absent for February–April 2024 (one tweet across all 14), although the big accounts go back to 2017. So this route serves the AI-agents window and not the restaking window.

| Account | Oct 2024 | Nov 2024 | Dec 2024 |
|---|---|---|---|
| eigenlayer | 134 | 65 | 96 |
| RenzoProtocol | 201 | 171 | 85 |
| pendle_fi | 251 | 299 | 307 |
| LidoFinance | 145 | 144 | 118 |
| ai16zdao | 9 | 352 | 394 |
| truth_terminal | 1,162 | 1,260 | 521 |
| shawmakesmagic | 1,305 | 3,002 | 1,797 |
| aixbt_agent | 0 | 11,222 | at least 44,888 (the query stopped at its 150,000-row limit) |
| VitalikButerin | 97 | 60 | 72 |
| binance | 356 | 426 | 452 |
| coinbase | 1,884 | 120 | 71 |
| CoinDesk | 901 | 646 | 593 |
| Cointelegraph | 1,385 | 1,534 | 1,368 |
| Cobie | 0 | 0 | 5 |

These are counts of archived tweet ids by posting month, retweets and replies included. Whether they are every tweet the account posted was not checked. On 25 EigenLayer tweets read in full, the archived `created_at` matched the time encoded in the tweet id on every one, and 9 were plain retweets. Limits: timelines of chosen accounts and not a keyword search, so no volume signal; text longer than 280 characters is cut at 280; the index query takes one to two minutes per account and sometimes times out. `scripts/fetch_wayback_x.py` collects them.

**Farcaster.** `scripts/fetch_farcaster.py` reads the public casts dump for both windows. See `docs/data_sources.md`.

Neither route needs an X login, a key or a payment. Keyword-level X volume for 2024 still needs the paid search API.

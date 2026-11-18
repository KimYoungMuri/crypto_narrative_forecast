# Data sources

Every source writes rows in one document schema (`narrative.sources.common.DOC_SCHEMA`):
`doc_id`, `source`, `subsource`, `published_at` (UTC), `title`, `text`, `url`, `author`, `retrieved_at`.
Nothing measured after publication (scores, comment counts, likes, today's market cap) is stored on a document.
Every fetch appends `ok` or `error` to `data/processed/fetch_log_sources.jsonl`. A failed day stays missing; nothing is filled in.

Collection settings (subreddits, windows, GitHub overrides, archived X accounts) are in `configs/sources.yaml`. The token terms of the news filter are in `configs/gdelt_terms.yaml`.

| Source | What | Time stamp | Script | Known limits |
|---|---|---|---|---|
| Reddit, Arctic Shift | Every post, full UTC day, 12 subreddits | `created_utc`, second precision | `scripts/fetch_reddit.py --window ID` | The subreddit list is a choice and therefore a sample. The API returns intermittent 422 or timeout errors; rerunning fills the missing days. |
| GDELT 2.0 GKG raw files | Crypto news by URL or page title, out of all world news GDELT saw | 15-minute crawl batch, at or after publication | `scripts/fetch_gdelt.py --window ID` | Titles only, no article body. About 0.66 GB is streamed per day and discarded. The DOC API cannot be used: it searches only recent months and rate-limits per IP. The filter is described below. |
| Binance daily bars | Every USDT spot pair, delisted pairs included | Daily UTC bars | `scripts/build_universe.py` | Tokens with no Binance USDT pair are missing (for example AI16Z and GOAT). |
| Universe | Top 200 by trailing 30-day median quote volume, using only bars that closed before the date | As of each UTC date | `scripts/build_universe.py` | This is the frozen fallback rule `volume_rank_not_market_cap`. No free market-cap history goes back before the trailing year (CoinGecko, CoinPaprika and the CoinMarketCap free tier all stop at 365 days), so the valuation screen stays off for 2024 decisions. |
| GitHub releases | Release notes from the projects' repos | `published_at` | `scripts/fetch_github.py --window ID` | CoinGecko repo links are missing for some projects (EigenLayer is filled by hand), and many DeFi projects publish no GitHub releases at all. READMEs are not collected, because today's README would leak later facts. Token matching is described below. |
| Farcaster casts | Crypto casts from the public `jc4p/farcaster-casts` dump | Signed by the author's client, second precision | `scripts/fetch_farcaster.py --window ID --window ID` | The dump ends on 2025-10-03 and lacks casts deleted before then. One pass reads about 12.6 GB. Many casts are written by bots. Details below. |
| X, archived tweets | Tweets of named accounts, from the Wayback Machine's JSON copies | `created_at`, second precision | `scripts/fetch_wayback_x.py --window ID` | Account timelines, not a search. Nothing for February–April 2024. Details below. |
| X/Twitter, by keyword | Not a corpus source | | | See `docs/x_data_feasibility.md`. Free datasets cover only Oct–Dec 2024; the paid API was not used. |

`scripts/build_corpus.py` merges the text sources into `data/processed/corpus/docs.parquet` and writes `coverage_by_day.csv`: documents per source per day, plus how many mention each pilot theme.

Order to run (each step skips days already saved, so a rerun fills only the gaps):

```bash
python scripts/build_universe.py
python scripts/fetch_github.py --window restaking-2024-03 --window ai-agents-2024-11 --extra-symbol VIRTUALUSDT
python scripts/fetch_reddit.py --window restaking-2024-03 --window ai-agents-2024-11
python scripts/fetch_gdelt.py  --window restaking-2024-03 --window ai-agents-2024-11
python scripts/fetch_farcaster.py --window restaking-2024-03 --window ai-agents-2024-11
python scripts/fetch_wayback_x.py --window ai-agents-2024-11
python scripts/build_corpus.py
```

`fetch_github.py` runs before the news and Farcaster fetches because it writes `data/raw/github/symbol_map.json`, the ticker list their filter reads.

The `full` window (2023-12-01 to 2026-09-30) uses the same commands. Measured on 2026-11-14: about 12 s per day for r/CryptoCurrency, a few seconds per day for the smaller subreddits, and about 1 minute per day for GDELT on a 12 MB/s link.

## How tokens are matched to CoinGecko

A Binance ticker is not unique on CoinGecko (LIT, ONE and TON each name several coins), so `fetch_github.py` resolves each one in this order and records which rule applied in `symbol_map.json` (`how`):

1. `override`: `github.coin_ids` in `configs/sources.yaml`, for pairs Binance has delisted. `null` means the project is no longer on CoinGecko, so the token gets no repo instead of a wrong one.
2. `binance_ticker`: CoinGecko's own table of Binance pairs, which names the coin behind each ticker.
3. `market_cap_guess`: the coin with that ticker and the largest market cap today. These were read by eye once; a new token landing here should be checked.

## The crypto filter for news and Farcaster

`narrative.sources.gdelt.build_matcher` keeps a title or URL when it has a general crypto word (`CORE`), or a word that is crypto only as written or beside a market word (`CASED` and `WEAK`: "Ripple" but not "ripples", "token" only next to "price" or "airdrop"), or a token name with no everyday meaning (`plain` in `configs/gdelt_terms.yaml`), or a market word such as "price" or "mainnet" together with an ambiguous name (`with_market_word`) or a ticker written as `(ZIL)` or `$LINK`. The word list was built from the tokens in the volume top 200 during the pilot windows. It decides which rows are collected and nothing else: clustering, the spike rule and ticker linking never read it. The Farcaster filter is the same rule plus the theme terms in `configs/x_probe_terms.yaml`.

## Farcaster

The dump is one Parquet file ordered by author id, so a window cannot be cut out by time: every row group is read once, for the six columns needed. `data/raw/farcaster/parts/` holds the crypto casts inside the windows, replies included, and `data/raw/farcaster/counts/` holds all casts per day, the denominator for a volume share. Reaction counts are a separate dataset and are not read. After cleaning, Farcaster goes to `data/processed/corpus/farcaster.parquet`; `build_corpus.py --with farcaster` merges it into `docs.parquet`. `docs/pilot_data_coverage.md` says why it is separate.

## Archived tweets

The Wayback Machine stores some tweets as X API v2 JSON under the tweet's URL, stamped with the second the tweet was posted. `fetch_wayback_x.py` lists those copies for each account in `wayback_x.accounts`, keeps the ones posted inside the window (the tweet id encodes its time), and reads the text. It needs no X login, key or payment, and it makes about one request per tweet to web.archive.org. Plain retweets are skipped. Like and view counts in the JSON are not stored. The account list is a choice made today, so these tweets are evidence text for retrieval, not a volume signal.

## Cleaning

`narrative.sources.clean` runs inside `build_corpus.py`. Raw files are never changed. The rules drop Farcaster replies, texts under 20 letters, generated price lines in the news, Farcaster tip and giveaway posts, non-English text, and repeated copies of the same text (the earliest stays). Each reads only the document's own text. `data/processed/corpus/cleaning_report.csv` counts what each rule dropped per source.

## Feeding the pipeline

`narrative.sources.adapter.to_posts` turns `docs.parquet` into the `posts` frame that `discover_events` and `retrieve` read, and `aliases_as_of` lists the tokens that were in the universe on a date. `scripts/pipeline_check.py` runs both on a slice with the frozen settings (`pip install -e ".[embed]"` first).

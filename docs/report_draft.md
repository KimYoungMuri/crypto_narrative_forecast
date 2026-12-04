# Report draft: data, Stage 1 results, limitations (2026-12-04)

A draft of the sections that the pilot has settled, for the Dec 15 report. `docs/report.md` keeps the section map. Numbers come from `docs/pilot_data_coverage.md`, `docs/pilot_run.md` and `docs/polymarket_data.md`. Ranking and return results go in once the review accepts events.

## Data

The pilot covers two windows of 64 days each: 2024-01-31 to 2024-04-03 (restaking) and 2024-10-01 to 2024-12-03 (AI agents). Each window holds the month under study, a 30-day baseline before it, and the 3-day decision lag.

The text corpus has 215,380 documents after cleaning. Reddit (Arctic Shift, 12 subreddits) gives 89,734 posts. GDELT gives 83,319 crypto news titles. GitHub gives release notes for the 315 tokens that entered the volume top 200 in either window. Every source has all 128 days. Cleaning reads only each document's own text: it drops posts under 20 letters, generated price lines, giveaway mechanics, non-English text and repeated text, keeping the earliest copy. A read of 40 random Reddit posts found 40 about crypto, and of 50 news titles about 47.

Two sources stay out of discovery. Farcaster gives 533,986 cleaned top-level casts, more than twice every other source together, and about half of a sample read by eye was machine-written filler that no text rule removes. X gives only archived tweets of nine accounts from the Wayback Machine, because X forbids automated collection and its search under-counts deleted posts. X text can serve as evidence; it does not measure volume.

No engagement count enters the data. A like or view count is read today, after the decision date, so it would leak.

Prices are Binance daily USDT bars. The universe is the top 200 by quote volume on each date, because point-in-time market caps for 2024 were not available without a paid API. The cost: AI16Z and GOAT, AI-agent leaders in November 2024, never had a Binance USDT pair and cannot be candidates.

Polymarket history comes from the public on-chain dataset of every fill since 2022 (`SII-WANGZJ/Polymarket_data`). Summed fills match the dataset's listed volume within 1% for a market whose life falls inside the scan, and the prices match known outcomes (the ether.fi airdrop contract reaches 0.999 the day after the airdrop).

## Method notes the reader needs

Discovery uses only text dated on or before the decision date. Documents are embedded once with the frozen `bge-small-en-v1.5` and clustered greedily at cosine 0.75. A cluster is an event when its daily count exceeds 3 standard deviations of its prior 30 days and the posts on the onset day name at least 4 universe tokens. The decision date is the onset plus 3 days. The clustering code was rewritten to keep one growing centroid array; a test checks that the labels are unchanged and the run takes about 2 minutes per window instead of not finishing.

All forward returns wait until two reviewers accept each event in `configs/pilot_events.yaml`. `scripts/run_evaluation.py` refuses to run before that, so the event set cannot be chosen by its returns.

## Results, Stage 1

Under the frozen rule the pilot finds 70 events (28 restaking window, 42 AI-agents window). Most are general market talk: the bitcoin record, the US election, meme coins, wallet help. Neither target narrative is among them.

The output shows two mechanical faults. The ticker match ignores case, so the words "people" and "not" link ConstitutionDAO and Notcoin, which appear in 18 and 19 of the 70 events. And the token minimum is tested only on the first spike day, so a cluster whose first spike names no token is dropped even when a later spike names many.

We fix both as one recorded change, decided before any return is read: a ticker counts only in capitals or after `$`, and the onset is the first spike day that names enough tokens. Under that rule there are 74 events. PEOPLE links fall from 18 events to 0 and NOT from 19 to 1. Single-post events fall from 9 to 4.

The fix does not find the target narratives, and we report that as the result. Restaking talk (373 matching documents) spreads across many clusters, and none spikes against its own February baseline, when EigenLayer points and the ether.fi launch already made it loud. The AI-agent cluster does become an event on 2024-11-07, but the tokens it is about are not in the Binance universe, so it has one laggard and nothing to rank. We did not tune the cluster threshold or the windows until the narratives appeared, since that would choose the rule by its result.

Eleven events have at least 4 laggards, the minimum for a top 3 to differ from a random 3. On a first read, the best candidate for a single narrative is the 2024-03-04 meme-coin rally; the others are election and bitcoin news, buying-advice threads, wallet help, and paid presale copy. The two-reviewer review decides which enter the return test.

## Polymarket

The restaking window has two related contracts, "EigenLayer airdrop by June 30?" and "Etherfi airdrop by June 30?", trading mostly under $2,000 a day. The AI-agents window has none with real volume. That is too thin for the planned transfer test, in which related contracts serve as a narrative's laggards. We report it as a case study and a limitation.

## Results, Stage 3

The pre-registered model, Llama 3.1 8B Instruct, ranked the 11 candidate events with the frozen prompt, retrieval settings and a strict JSON schema. It returned no picks: 7 abstentions and 4 schema failures. Each failure set the abstention flag and listed picks at once, which the validator rejects and the JSON schema cannot rule out. The abstentions give "missing evidence" as the reason, although every candidate had its 8 retrieved passages. On events that are mostly general market talk, declining to rank is reasonable; the stated reason is not. On the 17 events of the frozen rule it ranked one event, and its five picks cite headlines and release notes that do not support them. Limiting evidence to 7 days before the onset removed stale citations and changed nothing else.

An exploratory Mistral Small 3.1 24B did the opposite: 9 of 11 events grounded, 23 picks. Every pick passed the automatic check that the quote is a real span naming the asset. On a reading, about 5 are supported. The rest cite paid presale copy or complaint posts, cite lists from a month before the onset, contradict the laggard role, or rest on a wrong name match (Kusama the token, from Shytoshi Kusama the developer).

Taken together: the primary cell has nothing to evaluate, and the automatic grounding check is a floor that a larger model passes with unsupported citations. The reported grounding rate therefore comes from hand labels. Details: `docs/pilot_run.md`.

## Limitations

- Small N. At most 11 events can enter the return test, and likely fewer. Every interval is descriptive; the frozen config allows significance language only at 30 events.
- The universe is volume-ranked Binance pairs, which leaves out tokens listed only on-chain or elsewhere.
- Social coverage is Reddit and news titles. Half of Reddit bodies are removed or deleted, so most posts are titles only. X and Farcaster are not in discovery.
- The rule fix was chosen after seeing the frozen output, though before any return. Both runs are reported.
- The pre-registered model is Llama 3.1 8B. Any other model's ranking is exploratory.

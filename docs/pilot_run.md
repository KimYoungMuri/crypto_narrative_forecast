# First full pilot run (2026-12-02)

Definitions hash 310a450f… (main at 8e8cf7e). No forward return was computed. `scripts/run_evaluation.py` refuses until two reviewers accept events.

## What ran

`run_discovery.py` ran the frozen rules on every cleaned document in both windows: 102,866 in restaking and 73,003 in AI agents. It takes about 2 minutes per window. `cluster_embeddings` used to copy every centroid on every step. It now uses one growing array. A test checks that the labels equal the old ones, and `discover_events` gave the same 312 events on 12 random inputs.

## Result

| | Restaking | AI agents |
|---|---|---|
| Documents | 102,866 | 73,003 |
| Clusters | 4,387 | 4,036 |
| Events under the frozen rule | 28 | 42 |

Of the 70 events, 9 are a single post, 17 have at least 4 laggards (a top 3 against a random 3 needs more than 3), and those 17 start on 13 distinct days.

**Neither target narrative is an event.** Most events are general market talk: bitcoin record highs, the US election, meme coins, wallet help.

- **Restaking:** 373 documents match. They spread over many clusters. The largest has 55 of them, and none of the four clusters with the most restaking text has a spike day.
- **AI agents:** one cluster (1360, 378 documents) holds the theme. It spikes on Nov 1, 7, 12 and 19. The code tests the token minimum on the first spike day only, and Nov 1 names no token. Nov 7 names 7 universe tokens, but four or so are not about AI agents (see the next point).

**Ticker links are noisy.** The linker ignores case, so "people" links ConstitutionDAO (PEOPLE), "not" links Notcoin (NOT), "super" links SuperFarm (SUPER). ConstitutionDAO is in 18 of the 70 events and Notcoin in 19. With a wider denylist the count falls to 40 events, 8 with at least 4 laggards. That list was written after seeing the events, so it is a sketch and not a proposal to adopt as it is. A cleaner rule: a bare ticker counts only in capitals or with `$`.

## Proposed variant: capitals or `$`, and the first qualifying spike (2026-12-04)

Two switches, off by default so the frozen run is unchanged: `run_discovery.py --cased --first-qualifying --out-tag _variant`. With `--cased`, a ticker counts only in capitals or after a `$` (any case), and a name only with its first letter capitalized. With `--first-qualifying`, the onset is the first spike day whose posts link at least 4 tokens, not the first spike day only. Tests cover both. The output is `events_variant.parquet` and `review_sheet_variant.md`. No return was read.

| | Frozen | Variant |
|---|---|---|
| Events | 70 | 74 |
| With at least 4 laggards | 17, on 13 days | 11, on 9 days |
| Single-post events | 9 | 4 |
| Events linking ConstitutionDAO (PEOPLE) | 18 | 0 |
| Events linking Notcoin (NOT) | 19 | 1 |

- The case rule removes the word collisions without a hand-written list.
- The AI-agents cluster (1360) is now an event, onset 2024-11-07. Its linked tokens are bitcoin, chainlink, solana and zksync, with 1 laggard. The AI-agent tokens of that month (VIRTUAL, AI16Z, GOAT) are outside the Binance universe or not named by ticker, so the event has nothing to rank.
- A cluster of AI tokens appears on 2024-11-19 (bittensor, fetch-ai, io, near; terms NMR, PAAL, ORAI), with 2 laggards.
- Restaking is still not an event. The documents spread over many clusters at cosine 0.75, and none of them spikes.

Recommendation: adopt both switches as one recorded change to the frozen file, before any return is read, because each fixes a mechanical fault seen in the output. Do not tune the cluster threshold or the windows until the target narratives appear: that would choose the rule by its result. Report the two missing narratives as a finding about the rule.

## Decisions to make before any forward return is read

1. Ticker case rule, or a longer denylist.
2. Token minimum on the first spike day, or on the first spike day that meets it.
3. Minimum posts on the spike day (9 of 70 events are one post).
4. What to do about two narratives that the rule does not find: report it as the result, or widen the windows.

Changing 1 to 3 changes the frozen file and its hash. Decide once, record it, then run.

## Ranking, pre-registered model: Llama 3.1 8B Instruct (2026-12-04)

`scripts/run_pilot_ranking.sh` runs Llama 3.1 8B Instruct (fp16, Ollama, 16k context, temperature 0, strict JSON schema) with the frozen prompt and retrieval settings. The size guard confirmed the server read every prompt in full. The prompt was not edited after seeing outputs. No return was read.

| Run | Events ranked | Grounded | Abstained | Failed | Picks |
|---|---|---|---|---|---|
| Llama 3.1 8B, variant rule (the primary cell) | 11 | 0 | 7 | 4 | 0 |
| Llama 3.1 8B, frozen rule | 17 | 1 | 9 | 7 | 5 |
| Llama 3.1 8B, variant, evidence from 7 days before the onset (ablation) | 11 | 0 | 9 | 2 | 0 |
| Mistral Small 3.1 24B, variant (exploratory) | 11 | 9 | 0 | 2 | 23 |

- **Abstentions.** Llama abstains with "Missing evidence for ranking" although every laggard had its 8 passages (32 to 69 per prompt). On these events, mostly general market talk, abstaining is defensible. The stated reason is not accurate.
- **Failures.** All Llama failures are one kind: the answer sets `abstain: true` and also lists picks, which the schema validator rejects. The JSON schema sent to the server cannot express "picks only when not abstaining", so constrained decoding does not prevent it.
- **The one grounded answer** (frozen rule, `ai-agents-2024-11:36`, general Reddit talk) gives five picks with one copied reason ("mentioned in several posts as a potential investment opportunity") and cites month-old headlines and, for COTI, GitHub release version numbers. On a reading, none supports the pick.
- **The recency ablation** removes stale evidence (0 citations dated more than 14 days before the onset, against 27 of 64 for Mistral) but yields no picks.

**Consequence for the return test.** The primary cell has no picks to evaluate. Even if reviewers accept events, `run_evaluation.py` can report only abstentions for the pre-registered model. This is the pilot's Stage 3 result, and the report should say it plainly: on 2024 events found by the frozen rule, the pre-registered 8B model ranks nothing, and the larger exploratory model ranks everything with mostly unsupported citations. Neither is evidence about returns.

Grounding sheets for hand labels: `data/processed/pilot/grounding_<run>.csv`.

## Ranking, exploratory run (2026-12-04)

`run_ranking.py --model mistral-small3.1-16k --events-tag _variant` ranked the 11 variant events with at least 4 laggards, with the local Mistral Small 3.1 24B (Q4, 16k context through an Ollama alias, temperature 0). This is not the pre-registered Llama 3.1 8B, so it is exploratory and supports no return claim. No return was read. Output: `data/processed/pilot/ranking_mistral24b_variant.json`, also on the demo's Pilot events page.

9 of 11 events came back grounded with 23 picks. 2 failed the citation check, and one event returned 4 picks where the prompt asks for 3 (the evaluation keeps the top 3). One reader's labels of the 23 picks, to be checked by a second reader:

| Label (from the error taxonomy) | Picks | Examples |
|---|---|---|
| Supported: the quote ties the asset to this narrative | 5 | PEPE and FLOKI in the 2024-03-04 meme-coin rally |
| Citation does not support the claim | 8 | DOT and UNI cited from paid presale copy; SHIB, ETH and BNB from complaint posts ("ETH is a total disappointment") |
| Stale evidence: the quote is from about a month before the onset | 7 | EOS, TON and SOL cited from October "best altcoins" lists for a November event |
| Contradicts the laggard role | 2 | OP, whose own reason says it "has been the narrative's leader" |
| Wrong ticker link | 1 | KSM, from news naming Shytoshi Kusama, the Shiba Inu developer |

What this shows about the guards:
- The automatic grounding check passes a pick when the quote is a real span that names the asset. All 23 pass it, while about 5 are supported on a reading. The grounding rate in the report should come from a hand-labeled sample, not from the automatic check alone.
- Most reasons restate the prompt ("linked to the narrative by its own documents and has not been the narrative's leader"). They explain nothing that the event rule did not already decide.
- The capitals rule cannot stop a name that is also a person's surname (Kusama).
- Retrieval takes the 8 best passages from the whole window up to the decision date, so evidence can predate the narrative by weeks. A recency limit (for example, from the onset minus the 30-day baseline) is a change to consider before the Llama run, and it would be recorded.

## Ranking (first attempt)

`run_ranking.py` is written and reached a grounded answer on one event with a local model. The first run is discarded: Ollama used a 4,096-token context and cut the prompts silently. The runner now checks how many tokens the server read, and stops if they are too few. The pre-registered Llama 3.1 8B has not been run.

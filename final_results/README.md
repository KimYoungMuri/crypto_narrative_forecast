# Results

Two historical crypto narratives, run offline on local models. These are exploratory cases. Two events cannot show statistical significance (the rule sheet asks for at least 30 before any claim).

| File | What it shows |
| --- | --- |
| [`pilot_report.html`](pilot_report.html) | Full write-up: method, return tables, chart, coherence-filter results. Rebuild with `python scripts/render_pilot_report.py --check`. |
| [`pilot_demo.html`](pilot_demo.html) | Offline replay of each decision: candidates, retrieved passages, model picks and quotes. Open it in a browser. |
| `../data/processed/pilot/ranking_*.json` | Raw model outputs |
| `../data/processed/pilot/evaluation_*.csv` | Every return number below |

## Setup

- **Cases.** March 2024 meme-coin rally (`restaking-2024-03:108`, decision 2024-03-07). November 2024 US election (`ai-agents-2024-11:142`). Both were accepted by two human reviewers out of 11 candidates.
- **Models.** Llama 3.1 8B Instruct Q5_K_M and Mistral 7B Instruct v0.2 Q4_K_M, through Ollama 0.40.21, temperature 0, 16,384-token context. No paid API.
- **Trade.** Long the picked laggards, equal weight. Entry at the next UTC open after the decision, exit at the close after 1, 7 or 28 days, 20 bp round-trip cost.
- **Metric.** Ordinary percentage return at each horizon, net of cost, as in the report. The CSV files store log returns.

## Baselines

| Baseline | Definition |
| --- | --- |
| All laggards | Equal weight in every laggard the screen produced (the set the model chooses from) |
| All candidates | Equal weight in every linked token of the event, leaders included |
| Momentum | The top laggards by return from onset to decision, same count as the model's picks |
| Random laggards | Mean of 200 random draws of the same count from the laggards |
| BTC | Buy and hold Bitcoin over the same dates |

## Returns: onset z-score screen (main result)

| Event | Horizon (days) | Llama picks | Llama | All laggards | All candidates | Momentum | Random laggards | BTC |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| March 2024 | 1 | PEPE, FLOKI, SOL | +32.8% | +24.5% | +14.7% | +10.6% | +23.2% | +1.9% |
| March 2024 | 7 | PEPE, FLOKI, SOL | +55.7% | +40.4% | +23.1% | +20.8% | +38.8% | +6.8% |
| March 2024 | 28 | PEPE, FLOKI, SOL | +24.2% | +14.8% | +3.9% | +5.2% | +14.7% | +2.5% |
| Nov 2024 | 1 | DOGE, XRP | +15.8% | +19.5% | +9.9% | +26.7% | +20.2% | +4.8% |
| Nov 2024 | 7 | DOGE, XRP | +83.1% | +61.9% | +30.0% | +42.9% | +58.6% | +18.2% |
| Nov 2024 | 28 | DOGE, XRP | +236.0% | +175.9% | +100.0% | +81.1% | +154.5% | +30.2% |

Mistral abstained in both cases, so it has no portfolio.

## Returns: formation-return screen (sensitivity)

| Event | Horizon (days) | Llama picks | Llama | All laggards | All candidates | Momentum | Random laggards | BTC |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Nov 2024 | 1 | XRP, BTC | +4.8% | +3.0% | +9.9% | +4.8% | +2.8% | +4.8% |
| Nov 2024 | 7 | XRP, BTC | +59.0% | +38.7% | +30.0% | +59.0% | +33.0% | +18.2% |
| Nov 2024 | 28 | XRP, BTC | +197.7% | +163.5% | +100.0% | +197.7% | +139.9% | +30.2% |

The March formation-screen run had no grounded portfolio.

## Coherence filter (does the LLM agree with the human reviewers?)

11 candidate events, 2 accepted by humans. A filter keeps only events the model calls `coherent`.

| Screen | Kept | Precision | Recall | F1 |
| --- | --- | --- | --- | --- |
| No filter | 11 | 18.2% | 100% | 30.8% |
| Llama | 7 | 28.6% | 100% | 44.4% |
| Mistral | 4 | 50.0% | 100% | 66.7% |

## Representative outputs

Llama, March 2024, rank 1 (from `ranking_host_llama_onset_z21.json`):

> **PEPE**, score 0.9. "PEPE has a concrete connection to the meme-coin rally, with multiple mentions in the evidence as a leading meme coin."
> Citation `reddit:1b1sh1p`: "Pepe leads memecoin rally with blistering 118% surge over 48 hours"

Llama, November 2024, rank 1:

> **DOGE**. "Multiple sources indicate a strong connection between DOGE and a Trump election victory."
> Citation: "US Election Results: Bitcoin hits $75,000, Dogecoin spikes 17% as crypto market sees wave of optimism"

Mistral, March 2024, abstained: "The evidence does not provide clear and concrete connections, exposures, or catalysts for ranking exactly three candidates..."

## Failure cases and limits

1. **Small difference from the plain baseline.** The laggard pool had 4 tokens in March and 3 in November. Llama's portfolio left out only one laggard each time (TRX in March, SHIB in November). Most of its return is the return of the whole laggard pool.
2. **One-day loss in November.** At 1 day, Llama trailed all laggards (−3.7 points) and momentum (−11.0 points).
3. **Mistral abstained on both cases.** In November it gave no reason. Abstention is allowed, but it leaves nothing to compare.
4. **Llama copied momentum.** On the formation screen in November, Llama picked XRP and BTC, the same tokens as the momentum baseline, so the returns are identical.
5. **Weak citation passed the check.** For FLOKI, one quote was "Never ever trade (future) meme coins on exchanges...". It names the asset context, so it passed, but it does not support a bullish pick. The citation check verifies the quote, not the reasoning.
6. **Coherence filter kept spam.** Llama called both paid-presale events (`restaking-2024-03:585`, `:1127`) coherent. Mistral kept one of them (`:1127`) and the post-election BTC event that humans rejected.
7. **Reproduction.** The original full Llama prompts were not archived. Re-runs rebuild the evidence from the tracked snapshot and reproduced the same ordered picks on a CPU-only machine, but exact agreement depends on the runtime.

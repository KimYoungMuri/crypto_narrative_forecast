# Ariel's slides: data, discovery, Polymarket

Three slides for the data section (replaces the "02 / DATA" placeholder, slide 3 of the team deck). Speaker notes are what Ariel says, about 40-50 seconds a slide.

## Data & coverage

![Data & coverage](1_data_coverage.png)

I built the data side. We study two windows in 2024: restaking in March and AI agents in November, each with 30 days of history before it. Everything is free public data, and every source covers all 128 days. Reddit posts and news headlines are what we use to detect a narrative. GitHub release notes and archived tweets are evidence the model can quote. The tweets come from the Internet Archive, since X doesn't allow scraping. We left Farcaster out because about half of it is bots. And we never use likes or views, because those are counted today, after the decision date.

## Event discovery results

![Event discovery results](2_event_discovery.png)

Discovery runs before any model sees anything. It flags a topic when its daily post count jumps three standard deviations above its own last 30 days. Out of 215 thousand documents it flagged 74 spikes, and 11 had at least four tokens left to rank. None of them came from our two target narratives. Restaking was already loud in February, so March never stood out. AI agents did spike on November 7, but its tokens weren't on Binance, so there was nothing to rank. What it caught instead were broad moves like the March meme-coin rally and the election. We fixed one ticker bug before looking at any returns, and we didn't loosen the rule to force our narratives in.

## Polymarket prices

![Polymarket prices](3_polymarket.png)

We also pulled Polymarket, since its full trade history is public on-chain. We rebuilt daily prices for every market that names our narratives. The prices are accurate: these two restaking contracts, the EigenLayer and ether.fi airdrop markets, move on the exact day their news broke. But in 2024 they traded under two thousand dollars a day, and there was no AI-agent market at all. So it's too thin to test on, and we use it as a case study. 2025 and 2026 have far more crypto markets, so that's where a real test would go.

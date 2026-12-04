# Polymarket history for the pilot windows (2026-12-04)

## Source

The public on-chain dataset `SII-WANGZJ/Polymarket_data` (MIT licence, on Hugging Face). It holds every fill on Polymarket's exchange contracts from 2022-11-21 to 2026-10-04, read from Polygon. Ariel already had a copy (`markets.parquet`, 0.5 GB, and `orderfilled.parquet`, 127 GB). `scripts/fetch_polymarket_history.py` reads it. The fills are in time order, so only the 2024 row groups are read.

Kalshi data cannot help: the recordings Ariel has start in November 2026, long after both pilot windows.

## What is in it for the pilot

The markets whose question or event names a pilot narrative (EigenLayer, restaking, ether.fi, Renzo, Pendle, ai16z, Virtuals, AI agents, $GOAT, Fartcoin, Truth Terminal, aixbt) and that were open in either window. 24 markets, 1,390 market-days. Output: `data/processed/polymarket/markets.csv` and `daily.csv` (VWAP, last price, USDC volume and fill count per outcome per day).

| Window | Markets with real volume | Notes |
|---|---|---|
| Restaking, 2024-01-31 to 2024-04-03 | "EigenLayer airdrop by June 30?" from 2024-02-13; "Etherfi airdrop by June 30?" from 2024-02-22 | Mostly under $2,000 a day. The EigenLayer FDV markets open on 2024-04-03, the last day of the window. |
| AI agents, 2024-10-01 to 2024-12-03 | None | The $GOAT listing markets traded under $3,000 in total. "Will $Fartcoin hit $1b FDV in 2024?" opens on 2024-12-13, after the window. |

## Checks

- The amounts are uint256, little-endian, in millionths, as the dataset's README says. A first pass that read them big-endian gave absurd volumes; it was discarded.
- Each match emits one event per maker order plus one summary event whose taker is the exchange contract. The summary rows are dropped. Without that, volume doubles.
- For "Eigenlayer airdrop by September 30?", whose whole life falls inside the scan, the summed fills are $1,498,203 against $1,508,246 listed in `markets.csv` (99.3%).
- The prices match known outcomes. "Etherfi airdrop by June 30?" goes from 0.45 to 0.999 on 2024-03-19; the airdrop was on 2024-03-18. "EigenLayer airdrop by June 30?" falls from 0.56 to 0.31 on 2024-04-29 on $73k of volume, the day EigenLayer announced that its airdrop would not be transferable, and ends near 0.09.

## What it can and cannot do for the project

- It cannot be the Polymarket transfer test in `docs/PLAN.md` (related contracts as a narrative's laggards). In the pilot windows there are two thin contracts for restaking and none for AI agents. That is the "liquidity or history blocks a clean test" case the plan says to write down.
- It can be a case study, with the same point-in-time rules: on the restaking event dates the review accepts, what did the EigenLayer and ether.fi airdrop contracts price before and after the decision date? This reads prices after a decision date, so it waits for the two-reviewer acceptance, like every other forward number.
- A real transfer test needs windows where Polymarket listed many crypto contracts (2025 and 2026 have far more). That needs text for those windows too, which the corpus does not have yet. It is a limitation for the report, not work for this week.

# TA feedback log

TAs: Aman Upganlawar (au2327), Mayur Suhas Kulkarni (msk2277), Himanshu Jhawar (hj2713).

One office-hours meeting, on 2026-10-22 (online, link shared by Aman Upganlawar). The team wrote up the suggestions on 2026-10-25. Each row says where the repo or report shows the change.

| Date | TA | Suggestion | What we did | Where to see it |
| --- | --- | --- | --- | --- |
| 2026-10-22 | Aman Upganlawar | Start with 5–7 historical events, then expand | Ran 11 candidate events in two windows (March and November 2024). Two reviewers accepted 2. | `data/processed/pilot/`, `final_results/pilot_report.html` |
| 2026-10-22 | Aman Upganlawar | Some tokens will not move because of low liquidity or high valuation | Added a liquidity screen (at least $1M median daily quote volume). We dropped the valuation screen because point-in-time market caps were not available. | `configs/frozen_definitions.yaml` (`min_median_quote_volume_usd`, `valuation_screen`) |
| 2026-10-22 | Aman Upganlawar | Define every term precisely | Wrote every rule (spike, leader, laggard, horizon, cost) into one hashed rule sheet. Each result row stores the hash. | `configs/frozen_definitions.yaml`, `docs/architecture.md` |
| 2026-10-22 | Aman Upganlawar | Avoid lookahead from the date cutoff | Retrieval drops posts published after the decision day. Trades fill at the next open. The 2024 windows are after Llama 3.1's December 2023 cutoff. | `src/narrative/retrieve.py` (`filter_chunks`), `tests/test_pipeline.py` |
| 2026-10-22 | Aman Upganlawar | Estimate the right holding horizon | Report 1-, 7- and 28-day exits. | `final_results/README.md` |
| 2026-10-22 | Aman Upganlawar | Consider fine-tuning or a time-series model | Not done. Two labeled events are too few to fine-tune. We compared two LLMs and two screens instead. | `final_results/README.md`, limitations in `README.md` |
| 2026-10-22 | Aman Upganlawar | Equities and prediction markets as other targets | Polymarket prices for the matching election market are in the demo. Equities were not done. | `data/processed/polymarket/`, `docs/polymarket_data.md` |

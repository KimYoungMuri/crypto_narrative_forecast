"""Daily bars for every Binance USDT pair and the point-in-time top-200 by trailing median quote volume."""
from datetime import date

from narrative.config import PACKAGE_ROOT
from narrative.sources.binance_universe import fetch_bars, list_usdt_symbols, volume_universe
from narrative.sources.common import append_log

raw = PACKAGE_ROOT / "data" / "raw"
processed = PACKAGE_ROOT / "data" / "processed"
raw.mkdir(parents=True, exist_ok=True)
processed.mkdir(parents=True, exist_ok=True)
log_path = processed / "fetch_log_sources.jsonl"
symbols = list_usdt_symbols()
bars = fetch_bars(symbols, date(2023, 11, 1), date(2026, 9, 30), raw / "binance_cache", log=lambda m: print(m, flush=True))
bars.write_parquet(raw / "binance_usdt_1d.parquet")
append_log(log_path, [{"source": "binance", "item": "all_usdt_1d", "status": "ok", "rows": bars.height,
                       "symbols_listed": len(symbols), "symbols_with_bars": bars["symbol"].n_unique()}])
universe = volume_universe(bars, date(2023, 12, 1), date(2026, 9, 30))
universe.write_parquet(processed / "universe_volume_top200.parquet")
append_log(log_path, [{"source": "binance", "item": "universe_volume_top200", "status": "ok", "rows": universe.height}])
print("bars", bars.height, "symbols", bars["symbol"].n_unique(), "universe rows", universe.height)

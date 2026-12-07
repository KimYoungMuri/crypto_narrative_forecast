"""Calculate gross pre- and post-trade returns for the fixed onset-screen groups.

Run from the repository root after restoring data/raw/pilot_recovery:
    PYTHONPATH=src .venv/pilot/bin/python scripts/pilot_pre_post_returns.py
"""
import csv
import math
from datetime import timedelta
from pathlib import Path

import polars as pl

from narrative.pilot import bars_by_coin
from narrative.prices import holding_return

ROOT = Path('data/raw/pilot_recovery')
OUTPUT = Path('data/processed/pilot/pre_post_onset_z21.csv')
EVENT_IDS = ('restaking-2024-03:108', 'ai-agents-2024-11:142')


def calculate():
    events = pl.read_parquet(ROOT / 'events_fixed_onset_z21.parquet').to_dicts()
    rows = []
    for event_id in EVENT_IDS:
        matches = [event for event in events if event['event_id'] == event_id]
        if len(matches) != 1:
            raise ValueError(f'Expected exactly one event for {event_id}')
        event = matches[0]
        bars = bars_by_coin(event['td'] + timedelta(days=28), bars_path=ROOT / 'binance_usdt_1d.parquet',
                            symbol_map=ROOT / 'symbol_map.json')
        for group, field in (('Leaders', 'leaders'), ('All laggards', 'laggards')):
            coins = event[field]
            if not coins or len(set(coins)) != len(coins):
                raise ValueError(f'Empty or duplicate {field} in {event_id}')
            returns = {key: [] for key in ('pre_trade', 'day_1', 'day_7', 'day_28',
                                           'onset_to_day_1', 'onset_to_day_7', 'onset_to_day_28')}
            for coin in coins:
                selected = bars.filter((pl.col('symbol') == coin) &
                                       pl.col('session_date').is_in([event['t0'], event['td']]))
                start = selected.filter(pl.col('session_date') == event['t0'])
                end = selected.filter(pl.col('session_date') == event['td'])
                if start.height != 1 or end.height != 1:
                    raise ValueError(f'Missing or duplicate pre-trade endpoint for {event_id} {coin}')
                opening, closing = start['open'][0], end['close'][0]
                if opening is None or closing is None or not (math.isfinite(opening) and math.isfinite(closing)) or opening <= 0 or closing <= 0:
                    raise ValueError(f'Invalid pre-trade price for {event_id} {coin}')
                returns['pre_trade'].append(closing / opening - 1)
                for horizon in (1, 7, 28):
                    result = holding_return(bars, coin, event['td'], horizon, require_calendar_exit=True)
                    if result is None or not math.isfinite(result):
                        raise ValueError(f'Missing post-trade return for {event_id} {coin} {horizon}d')
                    returns[f'day_{horizon}'].append(math.expm1(result))
                    exit_date = event['td'] + timedelta(days=horizon)
                    exit_bar = bars.filter((pl.col('symbol') == coin) & (pl.col('session_date') == exit_date))
                    if exit_bar.height != 1:
                        raise ValueError(f'Missing or duplicate exit price for {event_id} {coin} {horizon}d')
                    exit_price = exit_bar['close'][0]
                    if exit_price is None or not math.isfinite(exit_price) or exit_price <= 0:
                        raise ValueError(f'Invalid exit price for {event_id} {coin} {horizon}d')
                    returns[f'onset_to_day_{horizon}'].append(exit_price / opening - 1)
            rows.append({'event_id': event_id, 'group': group, 'tokens': ','.join(coins),
                         'onset': event['t0'].isoformat(), 'decision': event['td'].isoformat(),
                         'entry': (event['td'] + timedelta(days=1)).isoformat(),
                         **{key: 100 * sum(values) / len(values) for key, values in returns.items()}})
    return rows


def main():
    rows = calculate()
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT.open('w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    for row in rows:
        print(row)


if __name__ == '__main__':
    main()

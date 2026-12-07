"""Reproduce the all-candidates baseline for the report's accepted pilot cases."""
from datetime import timedelta
from pathlib import Path
import json

import polars as pl

from narrative.config import load_definitions
from narrative.pilot import bars_by_coin, evaluate

ROOT = Path('data/raw/pilot_recovery')
OUTPUT = Path('data/processed/pilot/all_candidates_baseline.csv')
CASES = (
    ('onset_z21', 'events_fixed_onset_z21.parquet', 'ranking_host_llama_onset_z21.json',
     {'restaking-2024-03:108', 'ai-agents-2024-11:142'}),
    ('formation_reviewed', 'events_fixed_reviewed.parquet', 'ranking_host_llama_november_reviewed.json',
     {'ai-agents-2024-11:142'}),
)


def main():
    output = []
    for label, event_file, ranking_file, accepted in CASES:
        events = {e['event_id']: e for e in pl.read_parquet(ROOT / event_file).to_dicts() if e['event_id'] in accepted}
        if set(events) != accepted:
            raise ValueError(f'Missing events in {event_file}')
        ranking = json.loads((ROOT / ranking_file).read_text())
        if ranking['events_file'] != event_file or any(
            e['definitions_sha256'] != ranking['definitions_sha256'] for e in events.values()
        ):
            raise ValueError(f'Ranking and event definitions do not match: {ranking_file}')
        bars = bars_by_coin(max(e['td'] for e in events.values()) + timedelta(days=28),
                            bars_path=ROOT / 'binance_usdt_1d.parquet', symbol_map=ROOT / 'symbol_map.json')
        table = evaluate(events, ranking, accepted, bars, load_definitions())
        if table.height != len(accepted) * 3 or table['all_candidates_book'].null_count():
            raise ValueError(f'Incomplete candidate returns: {label}; {table.select("event_id", "horizon", "missing_candidates")}')
        output.append(table.with_columns(pl.lit(label).alias('screen')).select(
            'screen', 'event_id', 'horizon', 'all_candidates_book', 'excess_all_candidates', 'missing_candidates'))
    pl.concat(output).write_csv(OUTPUT)
    print(pl.read_csv(OUTPUT))


if __name__ == '__main__':
    main()

"""Leaders, laggards, and the event-study excess return."""

from __future__ import annotations

import math
from datetime import date

import numpy as np
import polars as pl

from narrative.prices import holding_return, median_quote_volume, return_between


def classify_assets(
    coin_ids: list[str],
    bars: pl.DataFrame,
    t0: date,
    td: date,
    leader_count: int = 3,
    min_median_quote_volume_usd: float = 1_000_000.0,
    market_caps: dict[str, float] | None = None,
    use_valuation_screen: bool = True,
    *,
    signed_returns: bool = False,
) -> dict[str, list[str]]:
    """Rank leaders by absolute t0-to-td return and screen laggards below the absolute-return median.

    The signed sensitivity uses rising leaders and the median signed return.
    market_caps must be the point-in-time value at td. Missing history drops the valuation screen.
    """
    realized = []
    for coin_id in coin_ids:
        value = return_between(bars, coin_id, t0, td)
        if value is None:
            continue
        realized.append((coin_id, value))
    if not realized:
        return {"leaders": [], "laggards": [], "valuation_screen": "not_applied"}
    measure = float if signed_returns else abs
    leader_candidates = [(coin, value) for coin, value in realized if value > 0 or not signed_returns]
    ordered = sorted(leader_candidates, key=lambda item: measure(item[1]), reverse=True)
    leaders = [coin for coin, _ in ordered[:leader_count]]
    threshold = float(np.median([measure(value) for _, value in realized]))
    rich_cutoff = None
    screen = "not_applied"
    if use_valuation_screen and market_caps:
        peer_caps = [market_caps[coin] for coin, _value in realized if coin in market_caps]
        if peer_caps:
            rich_cutoff = float(np.median(peer_caps))
            screen = "point_in_time_market_cap"
    laggards = []
    for coin_id, value in sorted(realized, key=lambda item: item[1], reverse=True):
        if coin_id in leaders or measure(value) >= threshold:
            continue
        volume = median_quote_volume(bars, coin_id, td)
        if volume is None or volume < min_median_quote_volume_usd:
            continue
        if rich_cutoff is not None and market_caps and market_caps.get(coin_id, 0.0) > rich_cutoff:
            continue
        laggards.append(coin_id)
    return {"leaders": leaders, "laggards": laggards, "valuation_screen": screen}


def _book_return(
    bars: pl.DataFrame,
    symbols: list[str],
    decision: date,
    horizon_days: int,
    cost_bps_round_trip: float,
) -> float | None:
    parts = []
    for symbol in symbols:
        value = holding_return(bars, symbol, decision, horizon_days, require_calendar_exit=True)
        if value is None:
            return None
        parts.append(value)
    if not parts:
        return None
    gross = math.log(float(np.mean(np.exp(parts))))
    return gross - cost_bps_round_trip / 10_000.0


def random_laggard_mean(
    bars: pl.DataFrame,
    pool: list[str],
    decision: date,
    horizon_days: int,
    k: int,
    draws: int,
    cost_bps_round_trip: float,
    rng: np.random.Generator,
) -> float | None:
    if not 0 < k <= len(pool) or draws <= 0:
        return None
    returns = [holding_return(bars, symbol, decision, horizon_days, require_calendar_exit=True) for symbol in pool]
    if any(value is None for value in returns):
        return None
    gross = np.exp(returns)
    samples = [math.log(float(gross[rng.choice(len(pool), size=k, replace=False)].mean())) for _ in range(draws)]
    return float(np.mean(samples)) - cost_bps_round_trip / 10_000.0


def excess_vs_random(
    bars: pl.DataFrame,
    picks: list[str],
    laggard_pool: list[str],
    decision: date,
    horizon_days: int,
    k: int,
    draws: int,
    cost_bps_round_trip: float,
    rng: np.random.Generator,
) -> dict | None:
    book = _book_return(bars, picks[:k], decision, horizon_days, cost_bps_round_trip)
    baseline = random_laggard_mean(
        bars, laggard_pool, decision, horizon_days, k, draws, cost_bps_round_trip, rng
    )
    if book is None or baseline is None:
        return None
    return {"book": book, "random_baseline": baseline, "excess": book - baseline}


def bootstrap_mean(values: list[float], n_boot: int, rng: np.random.Generator, min_events_for_claim: int) -> dict:
    array = np.asarray(values, dtype=np.float64)
    if len(array) == 0:
        return {"mean": None, "low": None, "high": None, "significance_claimed": False, "label": "empty"}
    means = []
    for _ in range(n_boot):
        draw = rng.choice(array, size=len(array), replace=True)
        means.append(float(draw.mean()))
    low, high = np.percentile(means, [2.5, 97.5])
    claimed = len(array) >= min_events_for_claim
    return {
        "mean": float(array.mean()),
        "low": float(low),
        "high": float(high),
        "n_events": int(len(array)),
        "significance_claimed": claimed,
        "label": "claim" if claimed else "descriptive_only",
    }


def btc_excess(book: float, btc_return: float) -> float:
    return book - btc_return


def log_return(start: float, end: float) -> float:
    return math.log(end / start)

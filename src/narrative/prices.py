"""Daily bar math. Fills use the next UTC session open after the decision date."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Iterable

import polars as pl

KLINE_COLUMNS = [
    "open_time",
    "open",
    "high",
    "low",
    "close",
    "volume",
    "close_time",
    "quote_volume",
    "trades",
    "taker_buy_base",
    "taker_buy_quote",
    "ignore",
]


def _as_utc_date(value: date | datetime | str) -> date:
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc).date()
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value)[:10])


def _epoch_to_datetime(series: pl.Series) -> pl.Series:
    sample = series.drop_nulls()
    if sample.len() == 0:
        return series.cast(pl.Datetime(time_unit="us", time_zone="UTC"))
    first = float(sample[0])
    if first > 1e14:
        unit = "us"
    elif first > 1e11:
        unit = "ms"
    else:
        unit = "s"
    return series.cast(pl.Int64).cast(pl.Datetime(time_unit=unit)).dt.replace_time_zone("UTC")


def normalize_bars(frame: pl.DataFrame) -> pl.DataFrame:
    """Return symbol, session_date, open, close, quote_volume."""
    required = {"symbol", "open_time", "open", "close", "quote_volume"}
    missing = required - set(frame.columns)
    if missing:
        raise ValueError(f"bars are missing columns: {sorted(missing)}")
    dated = frame.with_columns(_epoch_to_datetime(frame["open_time"]).alias("open_dt"))
    return (
        dated.with_columns(pl.col("open_dt").dt.date().alias("session_date"))
        .select(["symbol", "session_date", "open", "close", "quote_volume"])
        .with_columns(
            pl.col("open").cast(pl.Float64),
            pl.col("close").cast(pl.Float64),
            pl.col("quote_volume").cast(pl.Float64),
        )
        .sort(["symbol", "session_date"])
    )


def read_binance_kline_csv(path: str, symbol: str) -> pl.DataFrame:
    frame = pl.read_csv(
        path,
        has_header=False,
        new_columns=KLINE_COLUMNS,
        infer_schema_length=0,
    )
    return normalize_bars(frame.with_columns(pl.lit(symbol).alias("symbol")))


def entry_bar(bars: pl.DataFrame, symbol: str, decision: date | datetime | str) -> dict | None:
    """First daily bar strictly after the decision date. Its open is the fill."""
    decision_date = _as_utc_date(decision)
    rows = bars.filter(
        (pl.col("symbol") == symbol) & (pl.col("session_date") > decision_date)
    ).sort("session_date")
    if rows.is_empty():
        return None
    return rows.row(0, named=True)


def holding_return(
    bars: pl.DataFrame,
    symbol: str,
    decision: date | datetime | str,
    horizon_days: int,
    cost_bps_round_trip: float = 0.0,
    *,
    require_calendar_exit: bool = False,
) -> float | None:
    """Log return from the next open to the close of the horizon-th session, net of cost."""
    if horizon_days < 1:
        raise ValueError("horizon_days must be positive")
    decision_date = _as_utc_date(decision)
    symbol_bars = bars.filter(pl.col("symbol") == symbol).sort("session_date")
    future = symbol_bars.filter(pl.col("session_date") > decision_date)
    if future.height < horizon_days:
        return None
    entry = future.row(0, named=True)
    exit_row = future.row(horizon_days - 1, named=True)
    if require_calendar_exit and (
        entry["session_date"] != decision_date + timedelta(days=1)
        or exit_row["session_date"] != decision_date + timedelta(days=horizon_days)
    ):
        return None
    if entry["open"] <= 0 or exit_row["close"] <= 0:
        return None
    import math

    gross = math.log(exit_row["close"] / entry["open"])
    cost = cost_bps_round_trip / 10_000.0
    return gross - cost


def return_between(
    bars: pl.DataFrame,
    symbol: str,
    start: date | datetime | str,
    end: date | datetime | str,
) -> float | None:
    """Close-to-close log return from the start session to the end session, inclusive."""
    import math

    start_date = _as_utc_date(start)
    end_date = _as_utc_date(end)
    window = bars.filter(
        (pl.col("symbol") == symbol)
        & (pl.col("session_date") >= start_date)
        & (pl.col("session_date") <= end_date)
    ).sort("session_date")
    if window.height < 2:
        return None
    first = window.row(0, named=True)["close"]
    last = window.row(-1, named=True)["close"]
    if first <= 0 or last <= 0:
        return None
    return math.log(last / first)


def median_quote_volume(
    bars: pl.DataFrame,
    symbol: str,
    end: date | datetime | str,
    lookback_days: int = 30,
) -> float | None:
    end_date = _as_utc_date(end)
    start_date = end_date - timedelta(days=lookback_days)
    window = bars.filter(
        (pl.col("symbol") == symbol)
        & (pl.col("session_date") >= start_date)
        & (pl.col("session_date") <= end_date)
    )
    if window.is_empty():
        return None
    return float(window["quote_volume"].median())


def session_dates(bars: pl.DataFrame) -> Iterable[date]:
    return bars["session_date"].unique().sort().to_list()

"""Point-in-time universe from Binance daily bars, for the frozen fallback rule.

Free market-cap history before the trailing year is not available (CoinGecko, CoinPaprika and the CoinMarketCap
free tier all cap at about 365 days). frozen_definitions.yaml already names the fallback:
rank by trailing 30-day median quote volume, labeled volume_rank_not_market_cap.

Delisted pairs stay in the bucket, so a token that later died is still in its old universe (no survivorship).
"""

from __future__ import annotations

import io
import re
import time
import urllib.request
from urllib.parse import quote
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path
from urllib.error import HTTPError, URLError
from xml.etree import ElementTree

import polars as pl

from narrative.sources.common import USER_AGENT

BUCKET = "https://s3-ap-northeast-1.amazonaws.com/data.binance.vision"
FILES = "https://data.binance.vision/data/spot/monthly/klines/{symbol}/1d/{symbol}-1d-{month}.zip"
STABLE_OR_FIAT = {
    "USDC", "FDUSD", "TUSD", "BUSD", "DAI", "USDP", "PAX", "EUR", "GBP", "AUD", "TRY", "BRL", "AEUR", "EURI",
    "USDE", "XUSD", "RLUSD", "USD1", "BFUSD", "PYUSD", "USTC", "UST", "SUSD", "PAXG", "WBTC", "WBETH", "BNSOL",
}
LEVERAGED = re.compile(r"(UP|DOWN|BULL|BEAR)$")
NS = {"s3": "http://s3.amazonaws.com/doc/2006-03-01/"}


def _get(url: str, retries: int = 4) -> bytes | None:
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=60) as resp:
                return resp.read()
        except HTTPError as exc:
            exc.close()  # an unread error response otherwise keeps its socket open
            if exc.code == 404:
                return None
            time.sleep(3 * (attempt + 1))
        except (URLError, TimeoutError, ConnectionError):
            time.sleep(3 * (attempt + 1))
    raise RuntimeError(url)


def list_usdt_symbols() -> list[str]:
    symbols, marker = [], ""
    while True:
        body = _get(f"{BUCKET}?delimiter=/&prefix=data/spot/monthly/klines/&marker={quote(marker)}")
        root = ElementTree.fromstring(body)
        prefixes = [p.text for p in root.findall("s3:CommonPrefixes/s3:Prefix", NS)]
        symbols += [p.rstrip("/").split("/")[-1] for p in prefixes]
        truncated = root.findtext("s3:IsTruncated", namespaces=NS) == "true"
        marker = root.findtext("s3:NextMarker", namespaces=NS) or (prefixes[-1] if prefixes else "")
        if not truncated:
            break
    return sorted(
        s for s in symbols
        if s.endswith("USDT") and s[:-4] not in STABLE_OR_FIAT and not LEVERAGED.search(s[:-4])
    )


def months(start: date, end: date) -> list[str]:
    out, y, m = [], start.year, start.month
    while (y, m) <= (end.year, end.month):
        out.append(f"{y:04d}-{m:02d}")
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def symbol_months(symbol: str) -> list[str]:
    """Months that actually exist for a symbol, from the bucket listing (avoids blind 404s)."""
    body = _get(f"{BUCKET}?prefix=data/spot/monthly/klines/{quote(symbol)}/1d/")
    root = ElementTree.fromstring(body)
    keys = [k.text for k in root.findall("s3:Contents/s3:Key", NS)]
    return sorted({k.rsplit("-1d-", 1)[1].removesuffix(".zip") for k in keys if k.endswith(".zip")})


def _read_month(symbol: str, month: str) -> pl.DataFrame | None:
    payload = _get(FILES.format(symbol=quote(symbol), month=month))
    if payload is None:
        return None
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        raw = archive.read(archive.namelist()[0])
    frame = pl.read_csv(io.BytesIO(raw), has_header=False, new_columns=[
        "open_time", "open", "high", "low", "close", "volume", "close_time", "quote_volume",
        "trades", "taker_buy_base", "taker_buy_quote", "ignore"], schema_overrides={"open_time": pl.Int64})
    # Binance switched spot timestamps from ms to us in 2025.
    unit = "us" if frame["open_time"][0] > 10**14 else "ms"
    return frame.select(
        pl.lit(symbol).alias("symbol"),
        pl.col("open_time").cast(pl.Datetime(unit)).dt.date().alias("session_date"),
        pl.col("open").cast(pl.Float64),
        pl.col("high").cast(pl.Float64),
        pl.col("low").cast(pl.Float64),
        pl.col("close").cast(pl.Float64),
        pl.col("quote_volume").cast(pl.Float64),
    )


def fetch_bars(symbols: list[str], start: date, end: date, cache_dir: Path, workers: int = 8, log=print) -> pl.DataFrame:
    """One cached parquet per symbol, so an interrupted run resumes where it stopped."""
    wanted = set(months(start, end))
    cache_dir.mkdir(parents=True, exist_ok=True)

    def one(symbol: str):
        dest = cache_dir / f"{symbol}.parquet"
        if dest.exists():
            return pl.read_parquet(dest)
        parts = [f for m in symbol_months(symbol) if m in wanted for f in [_read_month(symbol, m)] if f is not None]
        frame = pl.concat(parts) if parts else pl.DataFrame(schema={"symbol": pl.Utf8, "session_date": pl.Date, "open": pl.Float64,
                                                                    "high": pl.Float64, "low": pl.Float64, "close": pl.Float64, "quote_volume": pl.Float64})
        frame.write_parquet(dest)
        return frame

    out = []
    with ThreadPoolExecutor(workers) as pool:
        for i, frame in enumerate(pool.map(one, symbols), 1):
            out.append(frame)
            if i % 50 == 0:
                log(f"binance bars: {i}/{len(symbols)} symbols")
    return pl.concat([f for f in out if f.height]).unique(["symbol", "session_date"]).sort(["symbol", "session_date"])


def volume_universe(bars: pl.DataFrame, start: date, end: date, size: int = 200, lookback: int = 30) -> pl.DataFrame:
    """For each date d: the `size` symbols with the highest median quote volume over [d - lookback, d - 1].
    Uses only bars that closed before d, so it is known at d's open."""
    rows = []
    d = start
    while d <= end:
        window = bars.filter((pl.col("session_date") >= d - timedelta(days=lookback)) & (pl.col("session_date") < d))
        ranked = (
            window.group_by("symbol")
            .agg(pl.col("quote_volume").median().alias("median_quote_volume"), pl.len().alias("days_listed"))
            .filter(pl.col("days_listed") >= lookback // 2)
            .sort("median_quote_volume", descending=True)
            .head(size)
            .with_row_index("rank", offset=1)
            .with_columns(pl.lit(d).alias("as_of"))
        )
        rows.append(ranked)
        d += timedelta(days=1)
    return pl.concat(rows).with_columns(pl.lit("volume_rank_not_market_cap").alias("rule"))

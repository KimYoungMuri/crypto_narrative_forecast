"""Download the small pilot corpus. Failures are recorded and do not invent rows."""

from __future__ import annotations

import io
import json
import time
import zipfile
from pathlib import Path
from urllib import parse, request
from urllib.error import HTTPError, URLError

import polars as pl

from narrative.config import DEFAULT_PILOT_EVENTS, PACKAGE_ROOT, load_yaml
from narrative.prices import read_binance_kline_csv

RAW = PACKAGE_ROOT / "data" / "raw"
PROCESSED = PACKAGE_ROOT / "data" / "processed"

SYMBOLS = [
    "BTCUSDT",
    "ETHUSDT",
    "SOLUSDT",
    "AVAXUSDT",
    "LINKUSDT",
    "NEARUSDT",
    "ATOMUSDT",
    "INJUSDT",
    "TIAUSDT",
    "ARBUSDT",
    "OPUSDT",
    "SUIUSDT",
    "APTUSDT",
    "FETUSDT",
    "WLDUSDT",
]
MONTHS = ["2024-03", "2024-11", "2025-01"]
COINGECKO_IDS = ["bitcoin", "ethereum", "solana", "avalanche-2", "chainlink"]


def _get(url: str, headers: dict | None = None, timeout: float = 60.0) -> bytes:
    req = request.Request(url, headers=headers or {"User-Agent": "narrative-forecast/0.1"})
    with request.urlopen(req, timeout=timeout) as response:
        return response.read()


def fetch_binance(raw_dir: Path = RAW) -> list[dict]:
    out_dir = raw_dir / "binance"
    out_dir.mkdir(parents=True, exist_ok=True)
    frames = []
    notes = []
    for symbol in SYMBOLS:
        for month in MONTHS:
            url = f"https://data.binance.vision/data/spot/monthly/klines/{symbol}/1d/{symbol}-1d-{month}.zip"
            dest = out_dir / f"{symbol}-1d-{month}.zip"
            try:
                payload = _get(url)
                dest.write_bytes(payload)
                with zipfile.ZipFile(io.BytesIO(payload)) as archive:
                    name = archive.namelist()[0]
                    csv_path = out_dir / name
                    csv_path.write_bytes(archive.read(name))
                    frames.append(read_binance_kline_csv(str(csv_path), symbol))
                notes.append({"source": "binance", "symbol": symbol, "month": month, "status": "ok"})
            except (HTTPError, URLError, TimeoutError, zipfile.BadZipFile, OSError) as exc:
                notes.append({"source": "binance", "symbol": symbol, "month": month, "status": "error", "detail": str(exc)})
    if frames:
        pl.concat(frames).write_parquet(raw_dir / "binance_bars.parquet")
    return notes


def fetch_coingecko(raw_dir: Path = RAW) -> list[dict]:
    notes = []
    raw_dir.mkdir(parents=True, exist_ok=True)
    try:
        listing = json.loads(_get("https://api.coingecko.com/api/v3/coins/list"))
        (raw_dir / "coingecko_list.json").write_text(json.dumps(listing))
        notes.append({"source": "coingecko", "item": "list", "status": "ok", "rows": len(listing)})
    except (HTTPError, URLError, TimeoutError, json.JSONDecodeError, OSError) as exc:
        notes.append({"source": "coingecko", "item": "list", "status": "error", "detail": str(exc)})
    charts = []
    for coin_id in COINGECKO_IDS:
        url = (
            "https://api.coingecko.com/api/v3/coins/"
            f"{coin_id}/market_chart?vs_currency=usd&days=365&interval=daily"
        )
        try:
            time.sleep(3)
            payload = json.loads(_get(url))
            (raw_dir / f"market_chart_{coin_id}.json").write_text(json.dumps(payload))
            caps = payload.get("market_caps", [])
            for ts, cap in caps:
                charts.append({"coin_id": coin_id, "ts_ms": ts, "market_cap": cap})
            notes.append(
                {
                    "source": "coingecko",
                    "item": coin_id,
                    "status": "ok",
                    "points": len(caps),
                    "detail": "keyless history is the trailing 365 days; 2024 caps need a paid plan",
                }
            )
        except (HTTPError, URLError, TimeoutError, json.JSONDecodeError, OSError) as exc:
            notes.append({"source": "coingecko", "item": coin_id, "status": "error", "detail": str(exc)})
    if charts:
        pl.DataFrame(charts).write_parquet(raw_dir / "market_caps.parquet")
    return notes


def fetch_gdelt(raw_dir: Path = RAW) -> list[dict]:
    windows = load_yaml(DEFAULT_PILOT_EVENTS)["collection_windows"]
    notes = []
    rows = []
    for window in windows:
        start = window["start"].replace("-", "") + "000000"
        end = window["end"].replace("-", "") + "235959"
        query = parse.quote(window["query"])
        url = (
            "https://api.gdeltproject.org/api/v2/doc/doc"
            f"?query={query}&mode=artlist&format=json&maxrecords=25"
            f"&startdatetime={start}&enddatetime={end}"
        )
        try:
            time.sleep(6)
            payload = json.loads(_get(url))
            articles = payload.get("articles", [])
            for article in articles:
                rows.append(
                    {
                        "window_id": window["id"],
                        "title": article.get("title", ""),
                        "url": article.get("url", ""),
                        "seendate": article.get("seendate", ""),
                        "source": article.get("domain", "gdelt"),
                    }
                )
            notes.append({"source": "gdelt", "item": window["id"], "status": "ok", "rows": len(articles)})
        except (HTTPError, URLError, TimeoutError, json.JSONDecodeError, OSError) as exc:
            notes.append({"source": "gdelt", "item": window["id"], "status": "error", "detail": str(exc)})
    if rows:
        pl.DataFrame(rows).write_parquet(raw_dir / "gdelt_articles.parquet")
    return notes


def fetch_reddit(raw_dir: Path = RAW) -> list[dict]:
    url = (
        "https://arctic-shift.photon-reddit.com/api/posts/search"
        "?subreddit=CryptoCurrency&after=2024-03-01&before=2024-03-03&limit=20"
    )
    try:
        payload = json.loads(_get(url))
        (raw_dir / "arctic_shift_sample.json").write_text(json.dumps(payload))
        data = payload.get("data", payload if isinstance(payload, list) else [])
        count = len(data) if isinstance(data, list) else 0
        return [{"source": "arctic_shift", "status": "ok", "rows": count}]
    except (HTTPError, URLError, TimeoutError, json.JSONDecodeError, OSError) as exc:
        return [{"source": "arctic_shift", "status": "error", "detail": str(exc)}]


def fetch_github(raw_dir: Path = RAW) -> list[dict]:
    url = "https://api.github.com/repos/ethereum/go-ethereum/releases?per_page=5"
    try:
        payload = json.loads(_get(url, headers={"User-Agent": "narrative-forecast/0.1", "Accept": "application/vnd.github+json"}))
        (raw_dir / "github_geth_releases.json").write_text(json.dumps(payload))
        return [{"source": "github", "status": "ok", "rows": len(payload) if isinstance(payload, list) else 0}]
    except (HTTPError, URLError, TimeoutError, json.JSONDecodeError, OSError) as exc:
        return [{"source": "github", "status": "error", "detail": str(exc)}]


def fetch_pilot(raw_dir: Path = RAW) -> pl.DataFrame:
    raw_dir.mkdir(parents=True, exist_ok=True)
    notes = []
    notes.extend(fetch_binance(raw_dir))
    notes.extend(fetch_coingecko(raw_dir))
    notes.extend(fetch_gdelt(raw_dir))
    notes.extend(fetch_reddit(raw_dir))
    notes.extend(fetch_github(raw_dir))
    frame = pl.DataFrame(notes)
    PROCESSED.mkdir(parents=True, exist_ok=True)
    frame.write_parquet(PROCESSED / "fetch_log.parquet")
    return frame

"""News titles from GDELT 2.0 GKG raw files (one zip per 15 minutes, free, back to 2015).

The DOC API only searches recent months and rate-limits per IP, so it cannot serve 2024 decisions.
Each GKG file is streamed, filtered to crypto by URL and page title, and discarded.
The filter is general crypto words (CORE, CASED, WEAK) plus token names and tickers from configs/gdelt_terms.yaml.
published_at is GDELT's crawl batch time, which is at or after the real publication, so it never leaks forward.
"""

from __future__ import annotations

import csv
import io
import json
import re
import time
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from html import unescape
from pathlib import Path
from urllib.error import HTTPError, URLError

import polars as pl

from narrative.sources.common import USER_AGENT, docs_frame, utc

BASE = "https://data.gdeltproject.org/gdeltv2/{stamp}.gkg.csv.zip"
# General crypto words. CORE is enough on its own. CASED words are enough only as written, in the title
# ("Ripple", not "ripples of war"; "Tether", not "untethered"). WEAK words have everyday meanings (the band
# Sleep Token, Samsung DeX, people named Satoshi), so they count only beside a market word.
CORE = re.compile(
    r"crypto|bitcoin|\bbtc\b|ethereum|blockchain|\bdefi\b|stablecoin|altcoin|memecoin|meme coin|web3|"
    r"solana|binance|coinbase|restak|eigenlayer|onchain|on-chain|\bnfts?\b|\bxrp\b|"
    r"dogecoin|\blayer[- ]?2s?\b|spot etf|tokeni[sz]",
    re.I,
)
CASED = re.compile(r"\b(Ripple(?! Effects?)|Tether|DAOs?|ETH(?! Zurich))\b")
WEAK = re.compile(r"\b(tokens?|dex|dao|satoshi|halving|ripple|tether|eth)\b", re.I)
MARKET = re.compile(
    r"\b(price|prices|token|tokens|coin|coins|trading|traders|rally|rallies|surge|surges|soars?|plunges?|mainnet|testnet|"
    r"staking|protocol|tvl|market cap|bullish|bearish|whales?|airdrop|listing|exchange|altcoins?|wallet)\b",
    re.I,
)
# A wider list, used only beside a WEAK word.
CONTEXT = re.compile(
    MARKET.pattern[:-3] + r"|market cap(?:italization)?|market|volume|unlocks?|mining|miners?|swaps?|liquidity|holders|"
    r"investors?|presale|burn|scams?|custody|sale|airdrop(?:s|ped)?|buy)\b",
    re.I,
)


def _alternation(terms: list[str]) -> str:
    return "|".join(re.escape(t) for t in sorted(terms, key=len, reverse=True))


def build_matcher(terms_path: Path | None = None, symbol_map: Path | None = None):
    """A function (url, title) -> bool. Without the two files it falls back to CORE alone."""
    from narrative.config import PACKAGE_ROOT, load_yaml

    terms_path = terms_path or PACKAGE_ROOT / "configs" / "gdelt_terms.yaml"
    symbol_map = symbol_map or PACKAGE_ROOT / "data" / "raw" / "github" / "symbol_map.json"
    terms = load_yaml(terms_path) if terms_path.exists() else {}
    plain = re.compile(rf"(?<![A-Za-z0-9])({_alternation(terms['plain'])})(?![A-Za-z0-9])", re.I) if terms.get("plain") else None
    ctx = (
        re.compile(rf"(?<![A-Za-z0-9])({_alternation(terms['with_market_word'])})(?![A-Za-z0-9])", re.I)
        if terms.get("with_market_word")
        else None
    )
    symbols = set()
    if symbol_map.exists():
        skip = {s.upper() for s in terms.get("skip_symbols", [])}
        symbols = {s for s in json.loads(symbol_map.read_text()) if len(s) >= 3 and s not in skip}
    ticker = re.compile(rf"(\(\$?({_alternation(sorted(symbols))})\)|\$({_alternation(sorted(symbols))})\b)") if symbols else None

    def is_crypto(url: str, title: str) -> bool:
        if CORE.search(url.replace("-", " ")) or CORE.search(title) or CASED.search(title):
            return True
        if WEAK.search(title) and CONTEXT.search(WEAK.sub(" ", title)):
            return True
        if plain is not None and (plain.search(title) or plain.search(url.replace("-", " "))):
            return True
        if not MARKET.search(title):
            return False
        if ticker is not None and ticker.search(title):  # case-sensitive: "(ZIL)", "$LINK"
            return True
        return ctx is not None and ctx.search(title) is not None

    return is_crypto


_MATCHER = None


def is_crypto(url: str, title: str) -> bool:
    global _MATCHER
    if _MATCHER is None:
        _MATCHER = build_matcher()
    return _MATCHER(url, title)


TITLE = re.compile(r"<PAGE_TITLE>(.*?)</PAGE_TITLE>", re.S)
csv.field_size_limit(1 << 30)


def stamps(day: date) -> list[str]:
    start = utc(day)
    return [(start + timedelta(minutes=15 * i)).strftime("%Y%m%d%H%M%S") for i in range(96)]


def parse_gkg(payload: bytes, retrieved_at: datetime) -> tuple[list[dict], int]:
    """Crypto rows of one GKG file and the total row count (the denominator for volume shares)."""
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        raw = archive.read(archive.namelist()[0]).decode("utf-8", errors="ignore")
    rows, total = [], 0
    for rec in csv.reader(io.StringIO(raw, newline=""), delimiter="\t", quoting=csv.QUOTE_NONE):
        if len(rec) < 5:
            continue
        total += 1
        url = rec[4]
        extras = rec[26] if len(rec) > 26 else ""
        match = TITLE.search(extras)
        title = unescape(match.group(1)).strip() if match else ""
        if not is_crypto(url, title):
            continue
        rows.append(
            {
                "doc_id": f"gdelt:{rec[0]}",
                "source": "gdelt",
                "subsource": rec[3],
                "published_at": datetime.strptime(rec[1], "%Y%m%d%H%M%S").replace(tzinfo=timezone.utc),
                "title": title,
                "text": "",
                "url": url,
                "author": None,
                "retrieved_at": retrieved_at,
            }
        )
    return rows, total


def fetch_stamp(stamp: str, retries: int = 4) -> bytes | None:
    for attempt in range(retries):
        try:
            req = urllib.request.Request(BASE.format(stamp=stamp), headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=120) as resp:
                return resp.read()
        except HTTPError as exc:
            if exc.code == 404:
                return None  # GDELT skips some 15-minute slots
            time.sleep(5 * (attempt + 1))
        except (URLError, TimeoutError, ConnectionError):
            time.sleep(5 * (attempt + 1))
    raise RuntimeError(f"gdelt {stamp}: retries exhausted")


def fetch_day(day: date, workers: int = 6) -> tuple[pl.DataFrame, dict]:
    now = datetime.now(timezone.utc)

    def one(stamp: str):
        payload = fetch_stamp(stamp)
        if payload is None:
            return stamp, None, 0, 0
        rows, total = parse_gkg(payload, now)
        return stamp, rows, total, len(payload)

    with ThreadPoolExecutor(workers) as pool:
        results = list(pool.map(one, stamps(day)))
    rows = [r for _, part, _, _ in results if part for r in part]
    missing = [s for s, part, _, _ in results if part is None]
    stats = {
        "articles_all": sum(t for _, _, t, _ in results),
        "crypto": len(rows),
        "missing_slots": len(missing),
        "bytes": sum(b for *_, b in results),
    }
    frame = docs_frame(rows).unique("url", keep="first", maintain_order=True)
    stats["crypto_unique_url"] = frame.height
    return frame, stats


def fetch_range(start: date, end: date, out_dir: Path, log) -> None:
    from narrative.sources.common import days

    for day in days(start, end):
        dest = out_dir / f"{day.isoformat()}.parquet"
        if dest.exists():
            continue
        try:
            frame, stats = fetch_day(day)
            dest.parent.mkdir(parents=True, exist_ok=True)
            frame.write_parquet(dest)
            log({"source": "gdelt", "item": str(day), "status": "ok", "rows": frame.height, **stats})
        except Exception as exc:
            log({"source": "gdelt", "item": str(day), "status": "error", "detail": f"{type(exc).__name__}: {exc}"[:300]})

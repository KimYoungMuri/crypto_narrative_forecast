"""Shared document schema, HTTP helper and fetch log.

Every text row carries the time it was published (UTC) and where it came from. Nothing measured later
(scores, comment counts, current market caps) is stored on a document.
"""

from __future__ import annotations

import json
import time
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError

import polars as pl

USER_AGENT = "narrative-forecast-research/0.1 (course project)"

DOC_SCHEMA = {
    "doc_id": pl.Utf8,          # "<source>:<native id>"
    "source": pl.Utf8,          # reddit | gdelt | github | farcaster | x
    "subsource": pl.Utf8,       # subreddit, news domain, repo, dataset
    "published_at": pl.Datetime("us", "UTC"),
    "title": pl.Utf8,
    "text": pl.Utf8,
    "url": pl.Utf8,
    "author": pl.Utf8,
    "retrieved_at": pl.Datetime("us", "UTC"),
}


def docs_frame(rows: list[dict]) -> pl.DataFrame:
    return pl.DataFrame(rows, schema=DOC_SCHEMA)


class RateLimited(RuntimeError):
    pass


def get_json(url: str, headers: dict | None = None, timeout: float = 90, retries: int = 5, backoff: float = 10.0):
    last = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, **(headers or {})})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                body = resp.read()
            try:
                return json.loads(body)
            except json.JSONDecodeError:
                text = body.decode(errors="ignore")
                if "limit requests" in text.lower():
                    raise RateLimited(text[:120])
                raise
        except RateLimited as exc:
            last = exc
        except HTTPError as exc:
            last = exc
            if exc.code not in (422, 429, 500, 502, 503, 504, 522, 524):
                raise
        except (URLError, TimeoutError, ConnectionError) as exc:
            last = exc
        time.sleep(backoff * (attempt + 1))
    raise last if last else RuntimeError(url)


def utc(d: date) -> datetime:
    return datetime(d.year, d.month, d.day, tzinfo=timezone.utc)


def days(start: date, end: date) -> list[date]:
    out, cur = [], start
    while cur <= end:
        out.append(cur)
        cur += timedelta(days=1)
    return out


def append_log(log_path: Path, rows: list[dict]) -> None:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("a") as fh:
        for row in rows:
            fh.write(json.dumps({"at": datetime.now(timezone.utc).isoformat(), **row}, default=str) + "\n")

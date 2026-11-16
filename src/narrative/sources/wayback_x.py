"""Tweets of named accounts, from the Internet Archive's Wayback Machine. No X login, API key or payment.

The archive keeps some tweets as X API v2 JSON, saved under the tweet's own URL at the second it was posted
(mimetype application/json in the CDX index). That copy has the text as first written and the creation time.
Coverage is by account and by period: for the accounts checked it runs from about May 2024, with nothing in
February to April 2024. It is a set of account timelines, not a keyword search, so it serves as evidence
text and not as a measure of how loud a topic was across X.
Like, reply and view counts in the JSON are not read.
"""

from __future__ import annotations

import gzip
import json
import re
import time
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError

from narrative.sources.common import USER_AGENT, docs_frame, utc

CDX = "https://web.archive.org/cdx/search/cdx"
STATUS = re.compile(r"/status/(\d{15,20})")
TWITTER_EPOCH_MS = 1288834974657


def tweet_time(tweet_id: str | int) -> datetime:
    """Creation time from the id itself (a snowflake), exact to the millisecond."""
    return datetime.fromtimestamp(((int(tweet_id) >> 22) + TWITTER_EPOCH_MS) / 1000, timezone.utc)


def _get(url: str, timeout: float = 120, retries: int = 4) -> bytes:
    last: Exception | None = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                body = resp.read()
            return gzip.decompress(body) if body[:2] == b"\x1f\x8b" else body
        except HTTPError as exc:
            last = exc
            if exc.code == 404:
                raise
        except (URLError, TimeoutError, ConnectionError) as exc:
            last = exc
        time.sleep(15 * (attempt + 1))
    raise last if last else RuntimeError(url)


def captures(handle: str, limit: int = 150000) -> list[tuple[str, str, str]]:
    """(tweet id, capture stamp, archived URL) for every JSON capture of the account's tweets. One request."""
    url = f"{CDX}?url=twitter.com/{handle}/status/*&output=json&fl=timestamp,original&filter=mimetype:application/json&collapse=urlkey&limit={limit}"
    rows = json.loads(_get(url))[1:]
    out, seen = [], set()
    for stamp, original in rows:
        found = STATUS.search(original)
        if found and found.group(1) not in seen:
            seen.add(found.group(1))
            out.append((found.group(1), stamp, original))
    return out


def in_windows(tweet_id: str, windows: list[tuple[date, date]]) -> bool:
    at = tweet_time(tweet_id)
    return any(utc(a) <= at < utc(b + timedelta(days=1)) for a, b in windows)


def to_doc(payload: dict, handle: str, retrieved_at: datetime) -> dict | None:
    """One archived API v2 response -> a document. Plain retweets are skipped: the text is cut short and is not the account's own."""
    data = payload.get("data") or {}
    if not data.get("id") or not data.get("created_at"):
        return None
    kinds = {r.get("type") for r in data.get("referenced_tweets") or []}
    if "retweeted" in kinds:
        return None
    text = (data.get("note_tweet") or {}).get("text") or data.get("text") or ""
    return {
        "doc_id": f"x:{data['id']}",
        "source": "x",
        "subsource": handle.lower(),
        "published_at": datetime.fromisoformat(data["created_at"].replace("Z", "+00:00")),
        "title": "",
        "text": text,
        "url": f"https://x.com/{handle}/status/{data['id']}",
        "author": handle.lower(),
        "retrieved_at": retrieved_at,
    }


def collect(handles: list[str], windows: list[tuple[date, date]], out_dir: Path, log, pause: float = 1.0, max_tweets: int = 3000) -> None:
    """One Parquet per account. An account already saved is skipped. max_tweets caps the requests per account."""
    out_dir.mkdir(parents=True, exist_ok=True)
    for handle in handles:
        dest = out_dir / f"{handle.lower()}.parquet"
        if dest.exists():
            continue
        try:
            wanted = [c for c in captures(handle) if in_windows(c[0], windows)]
            rows, retweets, failed = [], 0, 0
            now = datetime.now(timezone.utc)
            for tweet_id, stamp, original in wanted[:max_tweets]:
                try:
                    payload = json.loads(_get(f"https://web.archive.org/web/{stamp}id_/{original}"))
                except Exception:
                    failed += 1
                    continue
                doc = to_doc(payload, handle, now)
                if doc is None:
                    retweets += 1
                else:
                    rows.append(doc)
                time.sleep(pause)
            status = "ok" if not failed and len(wanted) <= max_tweets else "partial"
            if status == "ok" or rows:
                docs_frame(rows).unique("doc_id", keep="first").sort("published_at").write_parquet(dest)
            log({"source": "wayback_x", "item": handle, "status": status, "rows": len(rows), "archived_in_windows": len(wanted),
                 "retweets_or_empty": retweets, "failed": failed})
        except Exception as exc:
            log({"source": "wayback_x", "item": handle, "status": "error", "detail": f"{type(exc).__name__}: {exc}"[:300]})

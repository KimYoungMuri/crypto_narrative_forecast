"""Normalize dataset rows into one X post schema with provenance.

Temporary schema until the repository fixes one. Column `timestamp` matches discover.discover_events.
No engagement counts are kept: a dataset's like or retweet totals are measured at collection time,
not at the post's timestamp, so they would leak later information into a historical day.
"""

from __future__ import annotations

import hashlib
import re
import unicodedata
from datetime import datetime, timedelta, timezone

import polars as pl

TWITTER_EPOCH_MS = 1288834974657
STATUS_URL = re.compile(
    r"^https?://(?:www\.|mobile\.)?(?:twitter|x)\.com/([A-Za-z0-9_]{1,15})/status(?:es)?/([0-9]{6,20})"
)

POST_SCHEMA = {
    "post_id": pl.Utf8,
    "platform": pl.Utf8,
    "tweet_id": pl.Utf8,
    "source_url": pl.Utf8,
    "author_handle": pl.Utf8,
    "author_ref": pl.Utf8,
    "text": pl.Utf8,
    "timestamp": pl.Datetime("us", "UTC"),
    "timestamp_precision": pl.Utf8,
    "snowflake_time": pl.Datetime("us", "UTC"),
    "lang": pl.Utf8,
    "dataset": pl.Utf8,
    "dataset_revision": pl.Utf8,
    "dataset_file": pl.Utf8,
    "dataset_row_group": pl.Int64,
    "text_hash": pl.Utf8,
    "narratives": pl.List(pl.Utf8),
    "matched_terms": pl.List(pl.Utf8),
    "coin_ids": pl.List(pl.Utf8),
    "ingested_at": pl.Datetime("us", "UTC"),
}


def parse_status_url(url: str | None) -> tuple[str | None, str | None]:
    """(handle, tweet_id) for a real x.com or twitter.com status URL, else (None, None)."""
    if not url:
        return None, None
    match = STATUS_URL.match(url.strip())
    if not match:
        return None, None
    return match.group(1), match.group(2)


def snowflake_time(tweet_id: str | None) -> datetime | None:
    """Creation time encoded in a tweet ID (IDs after Nov 2010). Independent of the dataset's own date."""
    if not tweet_id:
        return None
    value = int(tweet_id)
    if value < (1 << 22) * 10**6:
        return None
    ms = (value >> 22) + TWITTER_EPOCH_MS
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc)


def text_hash(text: str) -> str:
    """Hash of case-folded text with URLs, mentions and whitespace collapsed, for near-exact duplicates."""
    folded = unicodedata.normalize("NFKC", text or "").lower()
    folded = re.sub(r"https?://\S+", "", folded)
    folded = re.sub(r"@\w+", "@", folded)
    folded = re.sub(r"\s+", " ", folded).strip()
    return hashlib.sha1(folded.encode()).hexdigest()


def parse_timestamp(value: str | datetime) -> tuple[datetime, str]:
    if isinstance(value, datetime):
        ts = value if value.tzinfo else value.replace(tzinfo=timezone.utc)
        return ts.astimezone(timezone.utc), "second"
    text = str(value).strip()
    if len(text) == 10:
        return datetime.strptime(text, "%Y-%m-%d").replace(tzinfo=timezone.utc), "day"
    return datetime.fromisoformat(text.replace("Z", "+00:00")).astimezone(timezone.utc), "second"


def make_post(
    *,
    text: str,
    timestamp: str | datetime,
    dataset: str,
    dataset_revision: str,
    dataset_file: str,
    dataset_row_group: int,
    url: str | None = None,
    author_ref: str | None = None,
    lang: str | None = None,
    narratives: dict[str, list[str]] | None = None,
    coin_ids: list[str] | None = None,
    ingested_at: datetime | None = None,
) -> dict:
    handle, tweet_id = parse_status_url(url)
    ts, precision = parse_timestamp(timestamp)
    digest = text_hash(text)
    narratives = narratives or {}
    if tweet_id:
        post_id = f"x:{tweet_id}"
    else:
        post_id = f"{dataset}:{hashlib.sha1(f'{digest}|{ts.isoformat()}|{author_ref}'.encode()).hexdigest()[:20]}"
    return {
        "post_id": post_id,
        "platform": "x",
        "tweet_id": tweet_id,
        "source_url": url if tweet_id else None,
        "author_handle": handle,
        "author_ref": author_ref,
        "text": text,
        "timestamp": ts,
        "timestamp_precision": precision,
        "snowflake_time": snowflake_time(tweet_id),
        "lang": lang,
        "dataset": dataset,
        "dataset_revision": dataset_revision,
        "dataset_file": dataset_file,
        "dataset_row_group": dataset_row_group,
        "text_hash": digest,
        "narratives": sorted(narratives),
        "matched_terms": sorted({t for terms in narratives.values() for t in terms}),
        "coin_ids": list(coin_ids or []),
        "ingested_at": ingested_at or datetime.now(timezone.utc),
    }


def to_frame(posts: list[dict]) -> pl.DataFrame:
    return pl.DataFrame(posts, schema=POST_SCHEMA)


def dedupe(posts: pl.DataFrame) -> pl.DataFrame:
    """Same tweet ID once; without an ID, same text hash on the same UTC day once (retweets, copy spam)."""
    with_id = posts.filter(pl.col("tweet_id").is_not_null()).unique("tweet_id", keep="first", maintain_order=True)
    without = posts.filter(pl.col("tweet_id").is_null())
    without = without.with_columns(pl.col("timestamp").dt.date().alias("_day")).unique(
        ["text_hash", "_day"], keep="first", maintain_order=True
    ).drop("_day")
    return pl.concat([with_id, without])


def to_chunks(posts: pl.DataFrame) -> pl.DataFrame:
    """Rows in the retrieve.py chunk shape. A day-precision post is published at that day's 23:59:59,
    so it can never be visible earlier in its day than it really was."""
    end_of_day = pl.col("timestamp").dt.truncate("1d") + pl.duration(hours=23, minutes=59, seconds=59)
    return posts.select(
        pl.col("post_id").alias("chunk_id"),
        pl.col("coin_ids").list.first().fill_null("").alias("asset"),
        pl.lit("x").alias("source"),
        pl.col("dataset").alias("heading"),
        pl.col("text"),
        pl.when(pl.col("timestamp_precision") == "day").then(end_of_day).otherwise(pl.col("timestamp")).alias("published_at"),
    )

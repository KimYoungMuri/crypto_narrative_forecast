"""Non-generative narrative scores. The ranker is not allowed to produce these."""

from __future__ import annotations

import math
from datetime import date, datetime, timedelta, timezone

import numpy as np
import polars as pl

from narrative.discover import l2_normalize


def _utc(value: date | datetime) -> datetime:
    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)
    return datetime(value.year, value.month, value.day, 23, 59, 59, tzinfo=timezone.utc)


def source_entropy(sources: list[str]) -> float:
    if not sources:
        return 0.0
    total = len(sources)
    counts: dict[str, int] = {}
    for source in sources:
        counts[source] = counts.get(source, 0) + 1
    entropy = 0.0
    for count in counts.values():
        share = count / total
        entropy -= share * math.log(share)
    return entropy


def novelty(today: np.ndarray, history: np.ndarray) -> float:
    """One minus cosine similarity between today's centroid and the prior centroid."""
    if len(today) == 0 or len(history) == 0:
        return 0.0
    current = l2_normalize(today.mean(axis=0, keepdims=True))[0]
    prior = l2_normalize(history.mean(axis=0, keepdims=True))[0]
    cosine = float(np.dot(current, prior))
    return 1.0 - cosine


def attention_z(today_count: int, history_counts: list[int]) -> float:
    if not history_counts:
        return 0.0
    array = np.asarray(history_counts, dtype=np.float64)
    scale = float(array.std(ddof=0))
    if scale == 0:
        return 0.0
    return (today_count - float(array.mean())) / scale


def score_cluster(
    posts: pl.DataFrame,
    embeddings: np.ndarray,
    decision: date | datetime,
    lookback_days: int = 30,
) -> dict[str, float]:
    decision_dt = _utc(decision)
    start = decision_dt - timedelta(days=lookback_days)
    timestamps = [_utc(ts) if not isinstance(ts, datetime) else _utc(ts) for ts in posts["timestamp"].to_list()]
    vectors = np.asarray(embeddings)
    today_mask = np.array([ts.date() == decision_dt.date() and ts <= decision_dt for ts in timestamps])
    history_mask = np.array([start <= ts < decision_dt.replace(hour=0, minute=0, second=0, microsecond=0) for ts in timestamps])
    history_days: dict[date, int] = {}
    for ts, keep in zip(timestamps, history_mask):
        if keep:
            history_days[ts.date()] = history_days.get(ts.date(), 0) + 1
    sources = [posts["source"].to_list()[i] for i, keep in enumerate(today_mask) if keep]
    if not sources:
        visible = [posts["source"].to_list()[i] for i, ts in enumerate(timestamps) if ts <= decision_dt]
        sources = visible
    return {
        "attention_z": attention_z(int(today_mask.sum()), list(history_days.values())),
        "source_entropy": source_entropy(sources),
        "novelty": novelty(vectors[today_mask], vectors[history_mask]),
        "doc_count": float((np.array([ts <= decision_dt for ts in timestamps])).sum()),
    }

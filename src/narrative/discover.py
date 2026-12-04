"""Trailing-window clusters and the spike rule.

BERTopic is not used here. A full-sample topic model leaks future documents into past labels.
The labeled-sample comparison lives in narrative.bertopic_baseline.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

import numpy as np
import polars as pl

from narrative.link_tickers import link_posts


def _as_utc(value: date | datetime) -> datetime:
    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)
    return datetime(value.year, value.month, value.day, tzinfo=timezone.utc)


def l2_normalize(vectors: np.ndarray) -> np.ndarray:
    array = np.asarray(vectors, dtype=np.float64)
    norms = np.linalg.norm(array, axis=1, keepdims=True)
    norms = np.maximum(norms, 1e-12)
    return array / norms


def cluster_embeddings(vectors: np.ndarray, threshold: float = 0.75) -> np.ndarray:
    """Greedy cosine clustering. Assignment uses only rows already placed, in input order."""
    if len(vectors) == 0:
        return np.array([], dtype=np.int64)
    normalized = l2_normalize(vectors)
    labels = np.full(len(normalized), -1, dtype=np.int64)
    # Centroids live in one growing array, so a step costs one matrix product and no copy.
    centroids = np.empty((1024, normalized.shape[1]), dtype=np.float64)
    counts: list[int] = []
    for index, vector in enumerate(normalized):
        used = len(counts)
        if used:
            scores = centroids[:used] @ vector
            best = int(np.argmax(scores))
            if float(scores[best]) >= threshold:
                labels[index] = best
                counts[best] += 1
                centroids[best] = l2_normalize((centroids[best] * (counts[best] - 1) + vector).reshape(1, -1))[0]
                continue
        if used == len(centroids):
            centroids = np.concatenate([centroids, np.empty_like(centroids)])
        centroids[used] = vector
        counts.append(1)
        labels[index] = used
    return labels


def spike_mask(daily_counts: np.ndarray, lookback: int, sigma: float) -> np.ndarray:
    """A day spikes when its count exceeds mean + sigma * std of the prior lookback days."""
    flags = np.zeros(len(daily_counts), dtype=bool)
    for index in range(lookback, len(daily_counts)):
        history = daily_counts[index - lookback : index].astype(np.float64)
        scale = float(history.std(ddof=0))
        center = float(history.mean())
        if scale == 0:
            flags[index] = daily_counts[index] > center
            continue
        flags[index] = daily_counts[index] > center + sigma * scale
    return flags


def _day_index(timestamps: list[datetime], as_of: datetime) -> list[date]:
    start = min(ts.date() for ts in timestamps)
    end = as_of.date()
    days = []
    cursor = start
    while cursor <= end:
        days.append(cursor)
        cursor += timedelta(days=1)
    return days


def discover_events(
    posts: pl.DataFrame,
    embeddings: np.ndarray,
    aliases: pl.DataFrame,
    as_of: datetime,
    ambiguous_symbols: list[str],
    spike_sigma: float = 3.0,
    spike_lookback_days: int = 30,
    min_linked_tokens: int = 4,
    decision_lag_days: int = 3,
    cluster_cosine_threshold: float = 0.75,
    cased_symbols: bool = False,
    onset: str = "first_spike",
) -> pl.DataFrame:
    """Events visible at as_of. Posts after as_of are dropped before clustering.

    The defaults are the frozen rule. onset="first_qualifying" is a proposed variant: the onset is the first spike day
    whose posts link at least min_linked_tokens tokens, rather than the first spike day only."""
    as_of = _as_utc(as_of)
    timestamps = [_as_utc(ts) for ts in posts["timestamp"].to_list()]
    keep = [ts <= as_of for ts in timestamps]
    if not any(keep):
        return _empty_events()
    visible = posts.filter(pl.Series(keep))
    visible_vectors = np.asarray(embeddings)[np.array(keep)]
    labels = cluster_embeddings(visible_vectors, threshold=cluster_cosine_threshold)
    linked = link_posts(visible, aliases, ambiguous_symbols, cased_symbols)
    linked = linked.with_columns(pl.Series("cluster_id", labels.tolist()))
    days = _day_index([_as_utc(ts) for ts in linked["timestamp"].to_list()], as_of)
    day_position = {day: position for position, day in enumerate(days)}
    doc_days = np.array([day_position[_as_utc(ts).date()] for ts in linked["timestamp"].to_list()])
    coin_lists = linked["coin_ids"].to_list()
    order = np.argsort(labels, kind="stable")
    cluster_ids, starts = np.unique(labels[order], return_index=True)
    rows = []
    for cluster_id, members in zip(cluster_ids.tolist(), np.split(order, starts[1:])):
        member_days = doc_days[members]
        counts = np.bincount(member_days, minlength=len(days))
        flags = spike_mask(counts, spike_lookback_days, spike_sigma)
        if not flags.any():
            continue
        candidates = np.flatnonzero(flags) if onset == "first_qualifying" else [int(np.argmax(flags))]
        for onset_index in candidates:
            linked_tokens = sorted({coin for m in members[member_days == onset_index] for coin in coin_lists[m]})
            if len(linked_tokens) >= min_linked_tokens:
                break
        else:
            continue
        onset_index = int(onset_index)
        onset_day = days[onset_index]
        decision = onset_day + timedelta(days=decision_lag_days)
        if datetime(decision.year, decision.month, decision.day, tzinfo=timezone.utc) > as_of:
            continue
        rows.append(
            {
                "cluster_id": int(cluster_id),
                "t0": onset_day,
                "td": decision,
                "coin_ids": linked_tokens,
                "spike_count": int(counts[onset_index]),
                "n_docs": int(len(members)),
            }
        )
    if not rows:
        return _empty_events()
    return pl.DataFrame(rows)


def _empty_events() -> pl.DataFrame:
    return pl.DataFrame(
        schema={
            "cluster_id": pl.Int64,
            "t0": pl.Date,
            "td": pl.Date,
            "coin_ids": pl.List(pl.Utf8),
            "spike_count": pl.Int64,
            "n_docs": pl.Int64,
        }
    )

"""Exact hybrid retrieval. Approximate nearest-neighbor search is intentionally absent.

Lecture 4: keyword search keeps tickers, dense search keeps paraphrases, and a greedy
ANN walk can stop on the wrong neighbor. Per decision date the candidate set is small,
so BM25 and cosine are both exact, then fused with reciprocal rank fusion.
"""

from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from datetime import date, datetime, time, timezone

import numpy as np
import polars as pl

from narrative.discover import l2_normalize

_TOKEN = re.compile(r"[a-z0-9$]+")


def tokenize(text: str) -> list[str]:
    return _TOKEN.findall(text.lower())


def _end_of_decision(decision: date | datetime) -> datetime:
    if isinstance(decision, datetime):
        if decision.tzinfo is None:
            return decision.replace(tzinfo=timezone.utc)
        return decision.astimezone(timezone.utc)
    return datetime.combine(decision, time(23, 59, 59), tzinfo=timezone.utc)


def filter_chunks(chunks: pl.DataFrame, decision: date | datetime) -> pl.DataFrame:
    """Drop any passage published after the decision close."""
    cutoff = _end_of_decision(decision)
    published = chunks["published_at"].to_list()
    keep = []
    for value in published:
        if not isinstance(value, datetime):
            value = datetime.combine(value, time(0, 0), tzinfo=timezone.utc)
        elif value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        keep.append(value.astimezone(timezone.utc) <= cutoff)
    return chunks.filter(pl.Series(keep))


class BM25Index:
    def __init__(self, texts: list[str], k1: float = 1.5, b: float = 0.75):
        self.k1 = k1
        self.b = b
        self.docs = [tokenize(text) for text in texts]
        self.doc_len = [len(doc) or 1 for doc in self.docs]
        self.avg_len = (sum(self.doc_len) / len(self.doc_len)) if self.doc_len else 1.0
        self.n = len(self.docs)
        df: dict[str, int] = defaultdict(int)
        term_freqs: list[Counter] = []
        for doc in self.docs:
            counts = Counter(doc)
            term_freqs.append(counts)
            for term in counts:
                df[term] += 1
        self.df = df
        self.term_freqs = term_freqs

    def idf(self, term: str) -> float:
        document_frequency = self.df.get(term, 0)
        return math.log(1.0 + (self.n - document_frequency + 0.5) / (document_frequency + 0.5))

    def scores(self, query: str) -> np.ndarray:
        result = np.zeros(self.n, dtype=np.float64)
        if self.n == 0:
            return result
        for term in set(tokenize(query)):
            weight = self.idf(term)
            for index, freqs in enumerate(self.term_freqs):
                frequency = freqs.get(term, 0)
                if frequency == 0:
                    continue
                denom = frequency + self.k1 * (1 - self.b + self.b * self.doc_len[index] / self.avg_len)
                result[index] += weight * (frequency * (self.k1 + 1)) / denom
        return result


def cosine_scores(query: np.ndarray, documents: np.ndarray) -> np.ndarray:
    if len(documents) == 0:
        return np.array([], dtype=np.float64)
    query_row = l2_normalize(np.asarray(query, dtype=np.float64).reshape(1, -1))[0]
    docs = l2_normalize(np.asarray(documents, dtype=np.float64))
    return docs @ query_row


def ranks_from_scores(scores: np.ndarray) -> list[int]:
    """Document positions, best score first. Ties break toward the earlier row."""
    order = sorted(range(len(scores)), key=lambda index: (-float(scores[index]), index))
    return order


def reciprocal_rank_fusion(rank_lists: list[list[int]], c: int = 60) -> list[int]:
    fused: dict[int, float] = defaultdict(float)
    for ranking in rank_lists:
        for position, doc_index in enumerate(ranking, start=1):
            fused[doc_index] += 1.0 / (c + position)
    return sorted(fused, key=lambda doc_index: (-fused[doc_index], doc_index))


def retrieve(
    chunks: pl.DataFrame,
    embeddings: np.ndarray,
    query: str,
    query_embedding: np.ndarray,
    decision: date | datetime,
    top_k: int = 8,
    rrf_c: int = 60,
) -> pl.DataFrame:
    """Timestamp filter, then exact BM25 and cosine, then RRF. No approximate index."""
    if chunks.height != len(embeddings):
        raise ValueError("chunks and embeddings must have the same length")
    cutoff = _end_of_decision(decision)
    published = chunks["published_at"].to_list()
    keep_idx = []
    for index, value in enumerate(published):
        if not isinstance(value, datetime):
            value = datetime.combine(value, time(0, 0), tzinfo=timezone.utc)
        elif value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        if value.astimezone(timezone.utc) <= cutoff:
            keep_idx.append(index)
    if not keep_idx:
        return chunks.clear()
    visible = chunks[keep_idx]
    visible_vectors = np.asarray(embeddings)[keep_idx]
    lexical = BM25Index(visible["text"].to_list()).scores(query)
    dense = cosine_scores(query_embedding, visible_vectors)
    fused = reciprocal_rank_fusion(
        [ranks_from_scores(lexical), ranks_from_scores(dense)],
        c=rrf_c,
    )
    chosen = fused[:top_k]
    return visible[chosen]

"""Labeled-sample BERTopic baseline.

Fit this only on a hand-labeled slice, and only to compare precision and Cohen's kappa.
Do not fit it on the full 2024-2026 corpus. topics_over_time uses the whole sample and
its default global tuning mixes later words into earlier labels.
"""

from __future__ import annotations


def fit_labeled_sample(documents: list[str], embeddings=None):
    """Return a BERTopic model fitted on the documents the caller already decided are in-sample."""
    try:
        from bertopic import BERTopic
    except ImportError as exc:
        raise ImportError(
            "bertopic is optional and is only the labeled-sample baseline. "
            "Install it when you score human labels. The walk-forward detector does not use it."
        ) from exc
    model = BERTopic(verbose=False)
    if embeddings is None:
        model.fit(documents)
    else:
        model.fit(documents, embeddings=embeddings)
    return model

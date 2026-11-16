"""Read chosen row groups of remote Parquet files, keep X posts whose text matches, and normalize them."""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone

import polars as pl
import pyarrow.parquet as pq

from narrative.xdata.index import RemoteFile
from narrative.xdata.match import TermMatcher, UniverseLinker
from narrative.xdata.normalize import make_post, parse_status_url  # noqa: F401
from narrative.xdata.remote import ByteBudget, RangeFile

# Column names per dataset family.
LAYOUTS = {
    "exorde": {"text": "original_text", "time": "date", "url": "url", "author": "author_hash", "lang": "language"},
    # url_encoded and username_encoded are encrypted by the miner (no real URL, ID or handle), so they are not read.
    "sn13": {"text": "text", "time": "datetime", "url": None, "author": None, "lang": None},
}


def column_ranges(meta, row_group: int, columns: list[str]) -> list[tuple[int, int]]:
    group = meta.row_group(row_group)
    out = []
    for i in range(group.num_columns):
        col = group.column(i)
        if col.path_in_schema.split(".")[0] in columns:
            start = col.dictionary_page_offset if col.has_dictionary_page and col.dictionary_page_offset else col.data_page_offset
            out.append((start, col.total_compressed_size))
    return out


def is_x_url(url: str | None) -> bool:
    return parse_status_url(url)[1] is not None


X_STATUS = r"^https?://(?:www\.|mobile\.)?(?:twitter|x)\.com/[A-Za-z0-9_]{1,15}/status(?:es)?/[0-9]{6,20}"


def scan_row_group(
    remote: RemoteFile,
    row_group: int,
    family: str,
    budget: ByteBudget,
    matcher: TermMatcher,
    linker: UniverseLinker | None = None,
    keep_generic: bool = False,
) -> tuple[list[dict], dict]:
    """Returns normalized matching posts and per-day tallies for every row read (the denominator).

    Counting is vectorized in Polars with superset patterns; the exact Python patterns run only on candidates."""
    layout = LAYOUTS[family]
    columns = [c for c in (layout["text"], layout["time"], layout["url"], layout["author"], layout["lang"]) if c]
    handle = RangeFile(remote.url, remote.size, budget)
    parquet = pq.ParquetFile(handle)
    handle.prefetch(column_ranges(parquet.metadata, row_group, columns))
    frame = pl.from_arrow(parquet.read_row_group(row_group, columns=columns))
    frame = frame.with_columns(
        pl.col(layout["time"]).cast(pl.Utf8).str.slice(0, 10).alias("_day"),
        pl.col(layout["text"]).fill_null("").alias("_text"),
    )
    tallies: dict[str, dict] = {"rows": _count(frame)}
    if family == "exorde":
        frame = frame.filter(pl.col(layout["url"]).fill_null("").str.contains(X_STATUS))
    tallies["x_rows"] = _count(frame)
    narrative_re, generic_re = matcher.prefilter()
    candidates = frame.filter(pl.col("_text").str.contains(narrative_re) | pl.col("_text").str.contains(generic_re))
    generic_counter: Counter = Counter()
    theme_counters: dict[str, Counter] = {"restaking": Counter(), "ai_agents": Counter()}
    now = datetime.now(timezone.utc)
    posts = []
    for row in candidates.iter_rows(named=True):
        text, day = row["_text"], row["_day"]
        generic = matcher.is_generic_crypto(text)
        hits = matcher.narrative_hits(text)
        if generic:
            generic_counter[day] += 1
        for name in hits:
            theme_counters.setdefault(name, Counter())[day] += 1
        if not hits and not (keep_generic and generic):
            continue
        posts.append(
            make_post(
                text=text,
                timestamp=row[layout["time"]],
                dataset=remote.repo,
                dataset_revision=remote.revision,
                dataset_file=remote.path,
                dataset_row_group=row_group,
                url=row[layout["url"]] if layout["url"] else None,
                author_ref=row[layout["author"]] if layout["author"] else None,
                lang=row[layout["lang"]] if layout["lang"] else None,
                narratives=hits,
                coin_ids=linker.link(text) if linker else [],
                ingested_at=now,
            )
        )
    tallies["generic_crypto"] = dict(generic_counter)
    for name, counter in theme_counters.items():
        tallies[name] = dict(counter)
    return posts, tallies


def _count(frame: pl.DataFrame) -> dict:
    counts = frame.group_by("_day").len()
    return dict(zip(counts["_day"].to_list(), counts["len"].to_list()))

"""Farcaster casts from the public `jc4p/farcaster-casts` dump (one 27 GB Parquet file, MIT licence).

The dump holds every cast its author had not deleted by 2025-10-03, so it ends there and it lacks deleted
casts. A cast cannot be edited, and its time stamp is signed by the author's client, to the second.
The file is ordered by author id, not by time, so every row group holds casts from every month. Only six
columns are read (about 12.6 GB of the 27 GB), filtered to the collection windows and to crypto text, and
discarded. The crypto filter is the news filter (narrative.sources.gdelt) plus the pilot theme terms.
No reaction counts are read: the dump keeps them in another dataset and they would leak later data.
"""

from __future__ import annotations

import re
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import polars as pl
import pyarrow.parquet as pq

from narrative.sources.common import DOC_SCHEMA, utc
from narrative.sources.gdelt import CORE, MARKET, WEAK, _alternation, build_matcher

REPO = "jc4p/farcaster-casts"
EPOCH = 1609459200  # Farcaster time counts seconds from 2021-01-01 UTC
COLUMNS = ["Fid", "Timestamp", "Hash", "Text", "ParentCastId", "ParentUrl"]
CHANNEL = re.compile(r"/~/channel/([^/?#]+)")


def subsource(parent_cast: str | None, parent_url: str | None) -> str:
    """reply | channel:<name> | feed. A reply has a parent cast; a channel post has a parent URL."""
    if parent_cast:
        return "reply"
    if parent_url:
        found = CHANNEL.search(parent_url)
        return f"channel:{found.group(1) if found else parent_url}"
    return "feed"


def build_keep(terms_path: Path | None = None, symbol_map: Path | None = None):
    """(superset regex for a vectorized first pass, exact function text -> bool)."""
    from narrative.config import PACKAGE_ROOT, load_yaml
    from narrative.xdata.match import TermMatcher

    terms_path = terms_path or PACKAGE_ROOT / "configs" / "gdelt_terms.yaml"
    news = build_matcher(terms_path, symbol_map)
    themes = TermMatcher()
    plain = load_yaml(terms_path).get("plain", []) if terms_path.exists() else []
    # Every text the exact rule accepts has a CORE or WEAK word (CASED words are WEAK words), a MARKET word, a plain name or a theme term.
    superset = "(?i)" + "|".join(
        p for p in (CORE.pattern, WEAK.pattern, MARKET.pattern, _alternation(plain), themes.prefilter()[0].removeprefix("(?i)")) if p
    )

    def keep(text: str) -> bool:
        return news("", text) or themes.any_narrative.search(text) is not None

    return superset, keep


def filter_group(frame: pl.DataFrame, windows: list[tuple[date, date]], superset: str, keep, retrieved_at: datetime):
    """One row group -> (crypto casts inside the windows as documents, casts per day inside the windows)."""
    frame = frame.with_columns(pl.from_epoch(pl.col("Timestamp") + EPOCH, time_unit="s").dt.replace_time_zone("UTC").alias("at"))
    inside = pl.any_horizontal([(pl.col("at") >= utc(a)) & (pl.col("at") < utc(b + timedelta(days=1))) for a, b in windows])
    frame = frame.filter(inside).with_columns(
        pl.col("Text").fill_null("").alias("Text"),
        (pl.col("ParentCastId").fill_null("") != "").alias("is_reply"),
    )
    counts = (
        frame.group_by(pl.col("at").dt.date().alias("day"))
        .agg(pl.len().alias("casts"), (~pl.col("is_reply")).sum().alias("top_level"))
        .sort("day")
    )
    candidates = frame.filter(pl.col("Text").str.contains(superset))
    rows = [
        {
            "doc_id": f"farcaster:{r['Hash']}",
            "source": "farcaster",
            "subsource": subsource(r["ParentCastId"], r["ParentUrl"]),
            "published_at": r["at"],
            "title": "",
            "text": r["Text"],
            "url": f"https://farcaster.xyz/~/conversations/{r['Hash']}",
            "author": f"fid:{r['Fid']}",
            "retrieved_at": retrieved_at,
        }
        for r in candidates.iter_rows(named=True)
        if keep(r["Text"])
    ]
    return pl.DataFrame(rows, schema=DOC_SCHEMA), counts


def collect(windows: list[tuple[date, date]], out_dir: Path, log, budget_gb: float = 14.0, workers: int = 3) -> None:
    """Scan every row group once. Finished groups are skipped on a rerun. Stops at budget_gb of network use."""
    from narrative.xdata.index import list_parquet
    from narrative.xdata.remote import BudgetExceeded, ByteBudget, RangeFile
    from narrative.xdata.sample import column_ranges

    remote = list_parquet(REPO)[0]  # pins the commit
    budget = ByteBudget(int(budget_gb * 1e9))
    meta = pq.ParquetFile(RangeFile(remote.url, remote.size, budget)).metadata
    superset, keep = build_keep()
    (out_dir / "parts").mkdir(parents=True, exist_ok=True)
    (out_dir / "counts").mkdir(parents=True, exist_ok=True)
    lock = threading.Lock()
    stopped = threading.Event()

    def one(group: int) -> None:
        part, counted = out_dir / "parts" / f"rg_{group:05d}.parquet", out_dir / "counts" / f"rg_{group:05d}.parquet"
        if counted.exists() or stopped.is_set():
            return
        try:
            handle = RangeFile(remote.url, remote.size, budget)
            with lock:  # the budget counter is shared
                handle.prefetch(column_ranges(meta, group, COLUMNS))
            frame = pl.from_arrow(pq.ParquetFile(handle, metadata=meta).read_row_group(group, columns=COLUMNS))
            docs, counts = filter_group(frame, windows, superset, keep, datetime.now(timezone.utc))
            docs.write_parquet(part)
            counts.write_parquet(counted)  # written last: its presence marks the group done
            log({"source": "farcaster", "item": f"rg_{group:05d}", "status": "ok", "rows": docs.height,
                 "casts_in_windows": int(counts["casts"].sum()), "revision": remote.revision, "gb_used": round(budget.used / 1e9, 2)})
        except BudgetExceeded as exc:
            stopped.set()
            log({"source": "farcaster", "item": f"rg_{group:05d}", "status": "error", "detail": str(exc)})
        except Exception as exc:
            log({"source": "farcaster", "item": f"rg_{group:05d}", "status": "error", "detail": f"{type(exc).__name__}: {exc}"[:300]})

    with ThreadPoolExecutor(workers) as pool:
        list(pool.map(one, range(meta.num_row_groups)))

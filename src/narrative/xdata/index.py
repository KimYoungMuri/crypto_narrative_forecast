"""Footer-only index of remote Parquet files: rows and time range per row group, no data pages read."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

import polars as pl
import pyarrow.parquet as pq

from narrative.xdata.remote import ByteBudget, RangeFile


@dataclass(frozen=True)
class RemoteFile:
    repo: str
    revision: str
    path: str
    size: int

    @property
    def url(self) -> str:
        return f"https://huggingface.co/datasets/{self.repo}/resolve/{self.revision}/{self.path}"


def list_parquet(repo: str) -> list[RemoteFile]:
    """One Hub API call. Pins the commit so every later read is reproducible."""
    from huggingface_hub import HfApi

    info = HfApi().dataset_info(repo, files_metadata=True)
    return [
        RemoteFile(repo, info.sha, s.rfilename, int(s.size))
        for s in info.siblings
        if s.rfilename.endswith(".parquet")
    ]


def _stat(value) -> str | None:
    if value is None:
        return None
    if isinstance(value, bytes):
        value = value.decode(errors="ignore")
    return str(value)


def footer_rows(remote: RemoteFile, time_col: str, budget: ByteBudget) -> list[dict]:
    meta = pq.ParquetFile(RangeFile(remote.url, remote.size, budget)).metadata
    names = [meta.schema.column(i).path for i in range(meta.num_columns)]
    t_index = names.index(time_col)
    rows = []
    for g in range(meta.num_row_groups):
        group = meta.row_group(g)
        stats = group.column(t_index).statistics
        has = stats is not None and stats.has_min_max
        rows.append(
            {
                "repo": remote.repo,
                "revision": remote.revision,
                "path": remote.path,
                "file_size": remote.size,
                "row_group": g,
                "num_rows": group.num_rows,
                "rg_bytes": group.total_byte_size,
                "t_min": _stat(stats.min) if has else None,
                "t_max": _stat(stats.max) if has else None,
                "columns": ",".join(names),
            }
        )
    return rows


def build_index(files: list[RemoteFile], time_col: str, budget: ByteBudget, workers: int = 4) -> pl.DataFrame:
    with ThreadPoolExecutor(workers) as pool:
        parts = list(pool.map(lambda f: footer_rows(f, time_col, budget), files))
    return pl.DataFrame([row for part in parts for row in part])

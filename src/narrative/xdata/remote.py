"""Seekable HTTP range reader, so PyArrow can read one Parquet footer or column chunk without the whole file.

Every byte fetched is counted against a budget. A probe that would exceed it raises instead of downloading.
"""

from __future__ import annotations

import io
from concurrent.futures import ThreadPoolExecutor
import time
import urllib.request
from urllib.error import HTTPError, URLError

USER_AGENT = "narrative-forecast-research/0.1"


class BudgetExceeded(RuntimeError):
    pass


class ByteBudget:
    def __init__(self, limit_bytes: int):
        self.limit = int(limit_bytes)
        self.used = 0
        self.requests = 0

    def charge(self, n: int) -> None:
        if self.used + n > self.limit:
            raise BudgetExceeded(f"budget {self.limit/1e6:.0f} MB would be exceeded ({self.used/1e6:.0f} MB used, {n/1e6:.1f} MB asked)")
        self.used += n
        self.requests += 1


def _request(url: str, headers: dict[str, str], retries: int = 5) -> tuple[bytes, dict[str, str]]:
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, **headers})
            with urllib.request.urlopen(req, timeout=120) as resp:
                return resp.read(), {k.lower(): v for k, v in resp.headers.items()}
        except HTTPError as exc:
            if exc.code in (429, 500, 502, 503, 504) and attempt < retries - 1:
                time.sleep(10 * (attempt + 1))
                continue
            raise
        except (URLError, TimeoutError, ConnectionError) as exc:
            if attempt < retries - 1:
                time.sleep(10 * (attempt + 1))
                continue
            raise
    raise RuntimeError("unreachable")


def head(url: str) -> dict[str, str]:
    """Size and commit headers from a one-byte ranged GET (HF resolve URLs redirect to a CDN)."""
    _, headers = _request(url, {"Range": "bytes=0-0"})
    return headers


class RangeFile(io.RawIOBase):
    """Read-only file over HTTP Range requests. Small reads are coalesced into `min_fetch` blocks."""

    def __init__(self, url: str, size: int, budget: ByteBudget, min_fetch: int = 1 << 16):
        self.url = url
        self.size = int(size)
        self.budget = budget
        self.min_fetch = min_fetch
        self.pos = 0
        self._cache_start = 0
        self._cache = b""
        self._blocks: list[tuple[int, bytes]] = []

    def prefetch(self, ranges: list[tuple[int, int]], piece: int = 8 << 20, workers: int = 8) -> None:
        """Fetch (start, length) ranges up front, one request each, merging neighbours closer than 1 MB."""
        merged: list[list[int]] = []
        for start, length in sorted(ranges):
            if merged and start <= merged[-1][1] + (1 << 20):
                merged[-1][1] = max(merged[-1][1], start + length)
            else:
                merged.append([start, start + length])
        pieces = [(a, min(a + piece, end)) for start, end in merged for a in range(start, end, piece)]
        for a, b in pieces:
            self.budget.charge(b - a)

        def fetch(span: tuple[int, int]) -> bytes:
            return _request(self.url, {"Range": f"bytes={span[0]}-{span[1] - 1}"})[0]

        with ThreadPoolExecutor(workers) as pool:
            bodies = list(pool.map(fetch, pieces))
        for start, end in merged:
            self._blocks.append((start, b"".join(body for (a, _), body in zip(pieces, bodies) if start <= a < end)))

    def readable(self) -> bool:
        return True

    def seekable(self) -> bool:
        return True

    def tell(self) -> int:
        return self.pos

    def seek(self, offset: int, whence: int = io.SEEK_SET) -> int:
        if whence == io.SEEK_SET:
            self.pos = offset
        elif whence == io.SEEK_CUR:
            self.pos += offset
        else:
            self.pos = self.size + offset
        return self.pos

    def read(self, n: int = -1) -> bytes:
        if n is None or n < 0:
            n = self.size - self.pos
        n = max(0, min(n, self.size - self.pos))
        if n == 0:
            return b""
        start, end = self.pos, self.pos + n
        for block_start, block in self._blocks:
            if block_start <= start and end <= block_start + len(block):
                self.pos = end
                return block[start - block_start : end - block_start]
        cache_end = self._cache_start + len(self._cache)
        if not (self._cache_start <= start and end <= cache_end):
            fetch_end = min(self.size, max(end, start + self.min_fetch))
            self.budget.charge(fetch_end - start)
            body, _ = _request(self.url, {"Range": f"bytes={start}-{fetch_end - 1}"})
            self._cache_start, self._cache = start, body
        offset = start - self._cache_start
        self.pos = end
        return self._cache[offset : offset + n]

    def readinto(self, buffer) -> int:
        data = self.read(len(buffer))
        buffer[: len(data)] = data
        return len(data)


def remote_size(url: str) -> int:
    return int(head(url)["content-range"].split("/")[-1])

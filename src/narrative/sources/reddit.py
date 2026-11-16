"""Reddit posts from Arctic Shift, one complete UTC day per file.

The old pilot fetch kept the first 100 posts of a day, so busy days were capped and looked flat.
This pages forward by created_utc until the day is exhausted.
"""

from __future__ import annotations

import time
import urllib.parse
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import polars as pl

from narrative.sources.common import docs_frame, get_json, utc

API = "https://arctic-shift.photon-reddit.com/api/posts/search"
FIELDS = "id,created_utc,subreddit,title,selftext,author,url"


def to_doc(post: dict, retrieved_at: datetime) -> dict:
    return {
        "doc_id": f"reddit:{post['id']}",
        "source": "reddit",
        "subsource": post.get("subreddit"),
        "published_at": datetime.fromtimestamp(int(post["created_utc"]), tz=timezone.utc),
        "title": post.get("title") or "",
        "text": post.get("selftext") or "",
        "url": f"https://www.reddit.com/r/{post.get('subreddit')}/comments/{post['id']}/",
        "author": post.get("author"),
        "retrieved_at": retrieved_at,
    }


def fetch_day(subreddit: str, day: date, page_size: int = 100, pause: float = 0.4, max_pages: int = 200) -> tuple[list[dict], int]:
    """All posts created in [day 00:00, day+1 00:00) UTC. Returns (posts, pages)."""
    start = int(utc(day).timestamp())
    end = int(utc(day + timedelta(days=1)).timestamp())
    cursor = start - 1  # `after` is exclusive
    seen: dict[str, dict] = {}
    pages = 0
    while pages < max_pages:
        query = urllib.parse.urlencode(
            {"subreddit": subreddit, "after": cursor, "before": end, "limit": page_size, "sort": "asc", "fields": FIELDS}
        )
        payload = get_json(f"{API}?{query}")
        if payload.get("error"):
            raise RuntimeError(f"arctic shift: {payload['error']}")
        batch = payload.get("data") or []
        pages += 1
        new = [p for p in batch if p["id"] not in seen]
        for p in new:
            seen[p["id"]] = p
        if len(batch) < page_size:
            break
        last = max(int(p["created_utc"]) for p in batch)
        # A full page that is all one second would loop; step past it.
        cursor = last if last > cursor else cursor + 1
        if not new:
            cursor += 1
        time.sleep(pause)
    else:
        raise RuntimeError(f"{subreddit} {day}: more than {max_pages} pages")
    posts = [p for p in seen.values() if start <= int(p["created_utc"]) < end]
    return posts, pages


def fetch_range(subreddits: list[str], start: date, end: date, out_dir: Path, log) -> None:
    from narrative.sources.common import days

    for sub in subreddits:
        for day in days(start, end):
            dest = out_dir / sub / f"{day.isoformat()}.parquet"
            if dest.exists():
                continue
            try:
                posts, pages = fetch_day(sub, day)
                now = datetime.now(timezone.utc)
                frame = docs_frame([to_doc(p, now) for p in posts])
                dest.parent.mkdir(parents=True, exist_ok=True)
                frame.write_parquet(dest)
                log({"source": "reddit", "item": f"{sub}/{day}", "status": "ok", "rows": frame.height, "pages": pages})
            except Exception as exc:  # recorded, never filled in
                log({"source": "reddit", "item": f"{sub}/{day}", "status": "error", "detail": f"{type(exc).__name__}: {exc}"[:300]})


def load(out_dir: Path) -> pl.DataFrame:
    files = sorted(out_dir.glob("*/*.parquet"))
    return pl.concat([pl.read_parquet(f) for f in files]) if files else docs_frame([])

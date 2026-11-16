"""Recall test for TwitterAPI.io advanced search against posts we already hold from Exorde.

Spends money only with TWITTERAPI_IO_KEY set and --max-usd given. Every request is counted
at the published price ($0.15 per 1k tweets, minimum $0.00015 per request) and the run stops before the cap.

  export TWITTERAPI_IO_KEY=...        # from the twitterapi.io dashboard
  python scripts/x_feasibility/twitterapi_probe.py --max-usd 0.25 --exorde OUT/exorde_sample/normalized_posts.parquet --out OUT/twitterapi_probe

For each probe window it reports: tweets returned, pages, cost, how many Exorde tweet IDs in that window
the API also returned (recall against a known set), and the min/max createdAt (does history reach back?).
Engagement counts in the response are dropped: they are measured now, not at the post's time.
"""

from __future__ import annotations

import argparse
import json
import os
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ENDPOINT = "https://api.twitterapi.io/twitter/tweet/advanced_search"
USD_PER_TWEET = 0.15 / 1000
MIN_USD_PER_REQUEST = 0.00015

# Windows chosen to overlap posts we already have (Exorde, 21 Nov 2024) or to test depth (Mar 2024, 2026).
PROBES = [
    {"id": "ai16z-2024-11-21", "query": "ai16z", "start": "2024-11-21T17:20:00", "end": "2024-11-21T17:35:00"},
    {"id": "virtuals-2024-11-21", "query": "virtuals", "start": "2024-11-21T16:00:00", "end": "2024-11-21T18:00:00"},
    {"id": "eigenlayer-2024-11-21", "query": "eigenlayer", "start": "2024-11-21T16:50:00", "end": "2024-11-21T17:30:00"},
    {"id": "eigenlayer-2024-03-11", "query": "eigenlayer", "start": "2024-03-11T17:00:00", "end": "2024-03-11T18:00:00"},
    {"id": "restaking-2024-01-15", "query": "restaking", "start": "2024-01-15T17:00:00", "end": "2024-01-15T18:00:00"},
    {"id": "prediction-market-2026-08-12", "query": '"prediction market" crypto', "start": "2026-08-12T17:00:00", "end": "2026-08-12T18:00:00"},
]


def unix(ts: str) -> int:
    return int(datetime.fromisoformat(ts).replace(tzinfo=timezone.utc).timestamp())


class Spend:
    def __init__(self, cap_usd: float):
        self.cap = cap_usd
        self.usd = 0.0

    def can_afford_page(self) -> bool:
        # Worst case for one more page: 20 tweets.
        return self.usd + max(MIN_USD_PER_REQUEST, 20 * USD_PER_TWEET) <= self.cap

    def charge(self, n_tweets: int) -> None:
        self.usd += max(MIN_USD_PER_REQUEST, n_tweets * USD_PER_TWEET)


def search_window(key: str, query: str, start: str, end: str, spend: Spend, max_pages: int) -> tuple[list[dict], int]:
    q = f"{query} since_time:{unix(start)} until_time:{unix(end)}"
    cursor, pages, tweets = "", 0, []
    while pages < max_pages and spend.can_afford_page():
        url = ENDPOINT + "?" + urllib.parse.urlencode({"query": q, "queryType": "Latest", "cursor": cursor})
        req = urllib.request.Request(url, headers={"X-API-Key": key})
        with urllib.request.urlopen(req, timeout=60) as resp:
            body = json.loads(resp.read())
        batch = body.get("tweets", [])
        spend.charge(len(batch))
        pages += 1
        for t in batch:
            tweets.append(
                {
                    "id": str(t.get("id")),
                    "url": t.get("url"),
                    "createdAt": t.get("createdAt"),
                    "author": (t.get("author") or {}).get("userName"),
                    "text": t.get("text"),
                }
            )
        if not body.get("has_next_page") or not body.get("next_cursor"):
            break
        cursor = body["next_cursor"]
        time.sleep(1.0)
    return tweets, pages


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-usd", type=float, required=True, help="hard cap; the free signup credit is at most $1")
    ap.add_argument("--max-pages", type=int, default=10, help="per probe window")
    ap.add_argument("--exorde", type=Path, help="normalized_posts.parquet from the Exorde sample, for recall")
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    key = os.environ.get("TWITTERAPI_IO_KEY")
    if not key:
        raise SystemExit("TWITTERAPI_IO_KEY is not set. Nothing was sent.")
    known: dict[str, set[str]] = {}
    if args.exorde:
        import polars as pl

        posts = pl.read_parquet(args.exorde)
        for p in PROBES:
            lo = datetime.fromisoformat(p["start"]).replace(tzinfo=timezone.utc)
            hi = datetime.fromisoformat(p["end"]).replace(tzinfo=timezone.utc)
            term = p["query"].strip('"').split('"')[0].lower()
            hit = posts.filter(
                (pl.col("timestamp") >= lo) & (pl.col("timestamp") < hi) & pl.col("text").str.to_lowercase().str.contains(term, literal=True)
            )
            known[p["id"]] = set(hit["tweet_id"].drop_nulls().to_list())
    args.out.mkdir(parents=True, exist_ok=True)
    spend = Spend(args.max_usd)
    report = []
    for p in PROBES:
        if not spend.can_afford_page():
            report.append({"probe": p["id"], "skipped": "budget"})
            continue
        tweets, pages = search_window(key, p["query"], p["start"], p["end"], spend, args.max_pages)
        (args.out / f"{p['id']}.json").write_text(json.dumps(tweets, indent=1))
        ids = {t["id"] for t in tweets}
        ref = known.get(p["id"], set())
        report.append(
            {
                "probe": p["id"],
                "returned": len(tweets),
                "pages": pages,
                "first_created": min((t["createdAt"] for t in tweets), default=None),
                "last_created": max((t["createdAt"] for t in tweets), default=None),
                "exorde_known": len(ref),
                "exorde_found": len(ref & ids),
                "spent_usd_so_far": round(spend.usd, 5),
            }
        )
        print(report[-1], flush=True)
    (args.out / "report.json").write_text(json.dumps(report, indent=1))
    print("total spend (estimated at list price): $", round(spend.usd, 4))


if __name__ == "__main__":
    main()

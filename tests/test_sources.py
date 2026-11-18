"""Offline tests for the text and universe sources. No network."""

import io
import zipfile
from datetime import date, datetime, timedelta, timezone

import polars as pl

from narrative.sources import github_releases, reddit
from narrative.sources.binance_universe import volume_universe
from narrative.sources.common import DOC_SCHEMA
from narrative.sources.gdelt import parse_gkg, stamps


def test_reddit_pages_through_a_busy_day_without_a_cap(monkeypatch):
    day = date(2024, 3, 11)
    start = int(datetime(2024, 3, 11, tzinfo=timezone.utc).timestamp())
    posts = [{"id": f"p{i}", "created_utc": start + i * 30, "subreddit": "CryptoCurrency", "title": f"t{i}"} for i in range(250)]
    posts.append({"id": "late", "created_utc": start + 86400 + 5, "subreddit": "CryptoCurrency", "title": "next day"})
    calls = []

    def fake_get_json(url, **_):
        params = dict(p.split("=", 1) for p in url.split("?", 1)[1].split("&"))
        after, before, limit = int(params["after"]), int(params["before"]), int(params["limit"])
        calls.append(after)
        batch = [p for p in posts if after < p["created_utc"] < before][:limit]
        return {"data": batch}

    monkeypatch.setattr(reddit, "get_json", fake_get_json)
    got, pages = reddit.fetch_day("CryptoCurrency", day, pause=0)
    assert len(got) == 250  # the old pilot fetch would have kept 100
    assert pages == 3
    assert all(start <= p["created_utc"] < start + 86400 for p in got)
    doc = reddit.to_doc(got[0], datetime.now(timezone.utc))
    assert set(doc) == set(DOC_SCHEMA)
    assert doc["published_at"] == datetime(2024, 3, 11, tzinfo=timezone.utc)
    assert "score" not in doc and "num_comments" not in doc


def _gkg_zip(rows: list[list[str]]) -> bytes:
    body = "\n".join("\t".join(r) for r in rows)
    sink = io.BytesIO()
    with zipfile.ZipFile(sink, "w") as archive:
        archive.writestr("20240311170000.gkg.csv", body)
    return sink.getvalue()


def _gkg_row(record: str, url: str, title: str) -> list[str]:
    row = [""] * 27
    row[0], row[1], row[3], row[4] = record, "20240311170000", "example.com", url
    row[26] = f"<PAGE_TITLE>{title}</PAGE_TITLE>"
    return row


def test_gdelt_keeps_crypto_by_url_or_title_and_counts_all_rows():
    payload = _gkg_zip(
        [
            _gkg_row("1", "https://example.com/markets/eigenlayer-tvl", "Markets wrap"),
            _gkg_row("2", "https://example.com/sports/final", "Bitcoin &amp; the World Cup"),
            _gkg_row("3", "https://example.com/weather", "Rain tomorrow"),
        ]
    )
    rows, total = parse_gkg(payload, datetime.now(timezone.utc))
    assert total == 3
    assert [r["doc_id"] for r in rows] == ["gdelt:1", "gdelt:2"]
    assert rows[1]["title"] == "Bitcoin & the World Cup"
    assert rows[0]["published_at"] == datetime(2024, 3, 11, 17, tzinfo=timezone.utc)
    assert len(stamps(date(2024, 3, 11))) == 96


def test_volume_universe_uses_only_bars_before_the_date():
    start = date(2024, 1, 1)
    rows = []
    for i in range(40):
        d = start + timedelta(days=i)
        rows.append({"symbol": "AAAUSDT", "session_date": d, "quote_volume": 100.0})
        # BBB is tiny until day 35, then huge. On day 35 itself it must not rank yet.
        rows.append({"symbol": "BBBUSDT", "session_date": d, "quote_volume": 1e9 if i >= 35 else 1.0})
    bars = pl.DataFrame(rows)
    uni = volume_universe(bars, start + timedelta(days=35), start + timedelta(days=35), size=1)
    assert uni["symbol"].to_list() == ["AAAUSDT"]
    assert uni["rule"][0] == "volume_rank_not_market_cap"


def test_github_release_docs_are_dated_and_skip_drafts(monkeypatch):
    monkeypatch.setattr(
        github_releases,
        "gh_api",
        lambda path: [
            {"id": 1, "tag_name": "v1", "name": "Mainnet", "published_at": "2024-03-01T10:00:00Z", "body": "notes", "html_url": "u", "author": {"login": "a"}},
            {"id": 2, "tag_name": "v2", "draft": True, "published_at": None},
        ],
    )
    rows = github_releases.releases("org/repo", "coin", datetime.now(timezone.utc))
    assert len(rows) == 1
    assert rows[0]["published_at"] == datetime(2024, 3, 1, 10, tzinfo=timezone.utc)
    assert github_releases.base_asset("1000PEPEUSDT") == "PEPE"


def test_symbol_resolution_prefers_binance_table_then_override():
    guess = {
        "LIT": {"coin_id": "lighter", "name": "Lighter"},
        "ONE": {"coin_id": "cross-2", "name": "ONEchain"},
        "ADA": {"coin_id": "cardano", "name": "Cardano"},
        "KEY": {"coin_id": "key-2", "name": "KEY"},
    }
    out = github_releases.resolve(guess, {"ONE": "harmony", "ADA": "cardano"}, {"LIT": "litentry", "KEY": None})
    assert out["ONE"] == {"coin_id": "harmony", "name": None, "how": "binance_ticker"}  # name refetched for a changed id
    assert out["ADA"] == {"coin_id": "cardano", "name": "Cardano", "how": "binance_ticker"}
    assert out["LIT"]["coin_id"] == "litentry" and out["LIT"]["how"] == "override"
    assert "KEY" not in out  # no CoinGecko entry: no repo, not a wrong one


def test_gdelt_filter_keeps_token_stories_and_drops_lookalikes(tmp_path):
    import json

    from narrative.config import PACKAGE_ROOT
    from narrative.sources.gdelt import build_matcher

    symbols = tmp_path / "symbol_map.json"
    symbols.write_text(json.dumps({"ZIL": {}, "LINK": {}, "ONE": {}}))
    keep = build_matcher(PACKAGE_ROOT / "configs" / "gdelt_terms.yaml", symbols)
    u = "https://example.com/a"
    assert keep(u, "Chainlink Price Forecast: How LINK's 7% Surge Could Spark Rally")
    assert keep(u, "Arbitrum Community Reverses Decision on Funding")  # a plain name needs no market word
    assert keep(u, "Zilliqa Tops One Day Trading Volume of $91.28 Million (ZIL)")
    assert keep(u, "Avalanche price jumps as traders pile in")
    assert not keep(u, "Woman survives avalanche that buried her head-down near Vancouver")
    assert not keep(u, "US, Jordanian militaries airdrop another 11,500 meals into northern Gaza")
    assert not keep(u, "Buy ONE get one free: trading tips (ONE)")  # skipped ticker
    assert keep(u, "Bitcoin zooms to record beyond $72,000")
    assert not keep(u, "Sleep Token add extra dates to 2024 UK arena tour")  # a band
    assert not keep(u, "Red Sea blockade ripples reach Israel's container ports")
    assert not keep("https://example.com/sport/player-2-of-the-week", "Forum thread")  # "layer 2" inside "player 2"
    assert keep(u, "Ripple to acquire Standard Custody")
    assert keep(u, "CoinEx Token (CET) One Day Volume Reaches $66,589.19")


def test_adapter_shapes_posts_and_limits_aliases_to_the_day(tmp_path):
    import json

    from narrative.sources.adapter import aliases_as_of, to_posts
    from narrative.sources.common import docs_frame

    now = datetime.now(timezone.utc)
    docs = docs_frame(
        [
            {"doc_id": "b", "source": "reddit", "subsource": "defi", "published_at": datetime(2024, 3, 2, tzinfo=timezone.utc),
             "title": "Later", "text": "x" * 5000, "url": "u", "author": None, "retrieved_at": now},
            {"doc_id": "a", "source": "gdelt", "subsource": "e.com", "published_at": datetime(2024, 3, 1, tzinfo=timezone.utc),
             "title": "Earlier", "text": "", "url": "u", "author": None, "retrieved_at": now},
        ]
    )
    posts = to_posts(docs)
    assert posts["post_id"].to_list() == ["a", "b"]  # time order, which the greedy clustering depends on
    assert {"timestamp", "published_at", "source", "text"} <= set(posts.columns)
    assert posts["text"].str.len_chars().max() == 1000
    universe = tmp_path / "u.parquet"
    pl.DataFrame({"as_of": [date(2024, 3, 1), date(2024, 11, 1)], "symbol": ["ETHUSDT", "EIGENUSDT"]}).write_parquet(universe)
    mapping = tmp_path / "m.json"
    mapping.write_text(json.dumps({"ETH": {"coin_id": "ethereum", "name": "Ethereum"}, "EIGEN": {"coin_id": "eigenlayer", "name": "EigenLayer"}}))
    assert aliases_as_of(date(2024, 3, 1), universe, mapping)["coin_id"].to_list() == ["ethereum"]  # EIGEN is not linkable in March


def test_farcaster_keeps_crypto_casts_inside_the_windows_and_counts_all():
    from narrative.sources.farcaster import EPOCH, build_keep, filter_group, subsource

    def stamp(*a):
        return int(datetime(*a, tzinfo=timezone.utc).timestamp()) - EPOCH

    frame = pl.DataFrame(
        {
            "Fid": [1, 1, 2, 3],
            "Timestamp": [stamp(2024, 3, 1, 12), stamp(2024, 3, 1, 13), stamp(2024, 3, 2, 9), stamp(2024, 6, 1)],
            "Hash": ["0xa", "0xb", "0xc", "0xd"],
            "Text": ["EigenLayer restaking points are live", "gm", "replying about bitcoin", "bitcoin outside the window"],
            "ParentCastId": ["", "", "9:0xff", ""],
            "ParentUrl": ["https://warpcast.com/~/channel/defi", "", "", ""],
        }
    )
    superset, keep = build_keep()
    docs, counts = filter_group(frame, [(date(2024, 1, 31), date(2024, 4, 3))], superset, keep, datetime.now(timezone.utc))
    assert docs["doc_id"].to_list() == ["farcaster:0xa", "farcaster:0xc"]
    assert docs["subsource"].to_list() == ["channel:defi", "reply"]
    assert docs["published_at"][0] == datetime(2024, 3, 1, 12, tzinfo=timezone.utc)
    assert set(docs.columns) == set(DOC_SCHEMA)
    assert counts["casts"].to_list() == [2, 1] and counts["top_level"].to_list() == [2, 0]  # "gm" counts in the denominator
    assert subsource("", "") == "feed"


def test_wayback_tweet_docs_use_the_archived_text_and_skip_retweets_and_counts():
    from narrative.sources.wayback_x import in_windows, to_doc, tweet_time

    assert tweet_time("1666481758672687104").replace(microsecond=0) == datetime(2023, 6, 7, 16, 26, 27, tzinfo=timezone.utc)  # the archived created_at
    assert in_windows("1666481758672687104", [(date(2023, 6, 7), date(2023, 6, 7))])
    assert not in_windows("1666481758672687104", [(date(2023, 6, 8), date(2023, 6, 30))])
    now = datetime.now(timezone.utc)
    own = {"data": {"id": "5", "created_at": "2024-11-01T10:00:00.000Z", "text": "short…", "note_tweet": {"text": "the full long post"},
                    "public_metrics": {"like_count": 9}, "referenced_tweets": [{"type": "quoted", "id": "4"}]}}
    doc = to_doc(own, "Virtuals_IO", now)
    assert set(doc) == set(DOC_SCHEMA)
    assert doc["text"] == "the full long post" and doc["subsource"] == "virtuals_io"
    assert doc["published_at"] == datetime(2024, 11, 1, 10, tzinfo=timezone.utc)
    assert "like_count" not in str(doc)
    retweet = {"data": {"id": "6", "created_at": "2024-11-01T10:00:00.000Z", "text": "RT @a: cut…", "referenced_tweets": [{"type": "retweeted", "id": "1"}]}}
    assert to_doc(retweet, "virtuals_io", now) is None


def test_cleaning_drops_noise_once_per_rule_and_keeps_the_earliest_copy():
    from narrative.sources.clean import clean
    from narrative.sources.common import docs_frame

    now = datetime.now(timezone.utc)

    def doc(i, source, sub, title, text, day=1):
        return {"doc_id": f"{source}:{i}", "source": source, "subsource": sub, "published_at": datetime(2024, 3, day, tzinfo=timezone.utc),
                "title": title, "text": text, "url": "u", "author": None, "retrieved_at": now}

    docs = docs_frame([
        doc(1, "gdelt", "a.com", "Zilliqa Price Tops $0.02 on Exchanges (ZIL)", ""),
        doc(2, "gdelt", "a.com", "EigenLayer opens restaking deposits again", "", day=2),
        doc(3, "gdelt", "a.com", "EigenLayer opens restaking deposits again", "", day=3),   # same site, later copy
        doc(4, "gdelt", "b.com", "EigenLayer opens restaking deposits again", "", day=4),   # another site: kept
        doc(5, "reddit", "defi", "Hbar", "[removed]"),
        doc(6, "reddit", "defi", "Is liquid restaking worth the risk right now?", "[removed]"),
        doc(7, "farcaster", "reply", "", "I agree, restaking yields look stretched to me"),
        doc(8, "farcaster", "feed", "", "like and recast to win 500 $DEGEN from the restaking pool"),
        doc(9, "farcaster", "feed", "", "ระบบนี้ดีมากเลย bitcoin ขึ้นแรงมากวันนี้ ทุกคนคิดว่ายังไง"),
        doc(10, "x", "ether_fi", "", "@a @b 👏 https://t.co/x"),
        doc(11, "github", "org/repo", "org/repo v1", ""),
    ])
    kept, report = clean(docs)
    assert sorted(kept["doc_id"].to_list()) == ["gdelt:2", "gdelt:4", "github:11", "reddit:6"]
    rows = {r["source"]: r for r in report.to_dicts()}
    assert rows["gdelt"]["price_bot"] == 1 and rows["gdelt"]["duplicate"] == 1
    assert rows["farcaster"]["farcaster_reply"] == 1 and rows["farcaster"]["promo"] == 1 and rows["farcaster"]["not_english"] == 1
    assert rows["reddit"]["too_short"] == 1 and rows["x"]["too_short"] == 1
    assert all(r["raw"] == r["kept"] + sum(r[k] for k in ("farcaster_reply", "too_short", "price_bot", "promo", "not_english", "duplicate")) for r in rows.values())

"""Cleaning rules between data/raw and the corpus. Raw files are never changed.

Each rule reads only the document's own text, so none of them can leak later information. Rules run in the
order of RULES and every dropped row is counted under the first rule that caught it, per source.
Not caught: fluent spam (coin shilling on Reddit, machine-written filler on Farcaster).
"""

from __future__ import annotations

import polars as pl

URL = r"https?://\S+"
# Sites that publish one generated sentence per token per day ("Zilliqa Price Tops $0.02 on Exchanges (ZIL)").
PRICE_BOT = (
    r"(?i)(price (tops|hits|reaches|up|down)\b|trading (up|down|[\d.]+%)|trading [\d.]+% (higher|lower)|"
    r"(market cap(italization)?|trading volume|volume) (of|hits|tops|reaches|achieves)\b|"
    r"(hits|tops|reaches|achieves) (self reported )?(market cap|24[- ]hour|one day|1-day)|self reported market cap)"
)
# Farcaster tip and giveaway mechanics.
PROMO = r"(?i)(\d+\s*\$degen\b|Ⓜ️|\blike\b.{0,40}\brecast\b|\brecast\b.{0,40}\bfollow\b|\?referrer=|start=r_)"

RULES = ["farcaster_reply", "too_short", "price_bot", "promo", "not_english", "duplicate"]


def clean(docs: pl.DataFrame) -> tuple[pl.DataFrame, pl.DataFrame]:
    """(kept documents, a count of dropped rows per source and rule)."""
    blob = (pl.col("title").fill_null("") + " " + pl.col("text").fill_null("")).str.replace_all(URL, " ").str.replace_all(r"\[(removed|deleted)\]", " ").str.replace_all(r"@\w+", " ")
    letters = blob.str.count_matches(r"\p{L}")
    ascii_letters = blob.str.count_matches(r"[A-Za-z]")
    github = pl.col("source") == "github"  # release notes are short and technical by nature
    work = docs.with_columns(
        blob.str.to_lowercase().str.replace_all(r"\s+", " ").str.strip_chars().alias("_norm"),
        letters.alias("_letters"),
        ascii_letters.alias("_ascii"),
    )
    # Copies: the same text again from the same site or subreddit, or anywhere on Farcaster. The earliest stays.
    scope = pl.when(pl.col("source") == "farcaster").then(pl.lit("")).otherwise(pl.col("subsource"))
    work = work.sort("published_at").with_columns(
        (pl.int_range(pl.len()).over("source", scope, "_norm") > 0).alias("_copy")
    )
    flags = {
        "farcaster_reply": (pl.col("source") == "farcaster") & (pl.col("subsource") == "reply"),
        "too_short": ~github & (pl.col("_letters") < 20),
        "price_bot": (pl.col("source") == "gdelt") & pl.col("title").fill_null("").str.contains(PRICE_BOT),
        "promo": (pl.col("source") == "farcaster") & pl.col("text").fill_null("").str.contains(PROMO),
        "not_english": ~github & (pl.col("_ascii") < 0.9 * pl.col("_letters")),
        "duplicate": ~github & pl.col("_copy"),
    }
    rule = pl.lit(None, dtype=pl.Utf8)
    for name in reversed(RULES):
        rule = pl.when(flags[name]).then(pl.lit(name)).otherwise(rule)
    work = work.with_columns(rule.alias("_rule"))
    report = (
        work.group_by("source")
        .agg(pl.len().alias("raw"), *[(pl.col("_rule") == name).sum().alias(name) for name in RULES], pl.col("_rule").is_null().sum().alias("kept"))
        .sort("source")
    )
    kept = work.filter(pl.col("_rule").is_null()).select(docs.columns)
    return kept, report

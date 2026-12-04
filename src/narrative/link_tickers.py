"""Deterministic ticker links. The model under test does not add names to the sample."""

from __future__ import annotations

import re

import polars as pl


def compile_aliases(aliases: pl.DataFrame, ambiguous_symbols: list[str], cased: bool = False) -> list[dict]:
    """cased=False is the frozen rule. cased=True is a proposed variant: a symbol counts only in capitals or after a $,
    and a name only with its first letter capitalized, so "near", "people" or "render" in ordinary prose link nothing."""
    blocked = {item.upper() for item in ambiguous_symbols}
    compiled = []
    for row in aliases.iter_rows(named=True):
        symbol = str(row["symbol"]).upper()
        if symbol in blocked or len(symbol) < 2:
            continue
        name = str(row["name"]).strip()
        if cased:
            patterns = [re.compile(rf"(?<![A-Za-z0-9])(?:\$(?i:{re.escape(symbol)})|{re.escape(symbol)})(?![A-Za-z0-9])")]
            if len(name) >= 4:
                patterns.append(re.compile(rf"(?<![A-Za-z0-9]){re.escape(name[0].upper())}(?i:{re.escape(name[1:])})(?![A-Za-z0-9])"))
        else:
            patterns = [re.compile(rf"(?i)(?<![A-Za-z0-9])\$?{re.escape(symbol)}(?![A-Za-z0-9])")]
            if len(name) >= 4:
                patterns.append(re.compile(rf"(?i)(?<![A-Za-z0-9]){re.escape(name)}(?![A-Za-z0-9])"))
        compiled.append({"coin_id": row["coin_id"], "symbol": symbol, "name": name, "patterns": patterns})
    return compiled


def link_text(text: str, compiled_aliases: list[dict]) -> list[str]:
    found: list[str] = []
    seen: set[str] = set()
    for alias in compiled_aliases:
        if any(pattern.search(text) for pattern in alias["patterns"]):
            if alias["coin_id"] not in seen:
                seen.add(alias["coin_id"])
                found.append(alias["coin_id"])
    return found


def link_posts(posts: pl.DataFrame, aliases: pl.DataFrame, ambiguous_symbols: list[str], cased: bool = False) -> pl.DataFrame:
    compiled = compile_aliases(aliases, ambiguous_symbols, cased)
    links = [link_text(text, compiled) for text in posts["text"].to_list()]
    return posts.with_columns(pl.Series("coin_ids", links))

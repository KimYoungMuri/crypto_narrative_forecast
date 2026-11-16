"""Text filters. Relevance is decided from the post text, never from a dataset's topic label."""

from __future__ import annotations

import re
from pathlib import Path

import polars as pl

from narrative.config import PACKAGE_ROOT, load_yaml
from narrative.link_tickers import link_text

DEFAULT_TERMS = PACKAGE_ROOT / "configs" / "x_probe_terms.yaml"
CASHTAG = re.compile(r"(?<![A-Za-z0-9$])\$([A-Za-z][A-Za-z0-9]{1,9})(?![A-Za-z0-9])")


def term_pattern(term: str) -> re.Pattern:
    body = re.escape(term.lstrip("$"))
    body = body.replace(r"\ ", r"[\s\-_]?")  # "ai agent" also matches "ai-agent", "aiagent"
    prefix = r"\$" if term.startswith("$") else ""
    return re.compile(rf"(?i)(?<![\w$]){prefix}{body}(?!\w)")


class TermMatcher:
    def __init__(self, terms_path: Path | str = DEFAULT_TERMS):
        spec = load_yaml(terms_path)
        self.spec_narratives = spec["narratives"]
        self.spec_generic = spec["generic_crypto"]
        self.narratives = {
            name: [(term, term_pattern(term)) for term in terms] for name, terms in spec["narratives"].items()
        }
        self.generic = [(term, term_pattern(term)) for term in spec["generic_crypto"]]
        alternation = "|".join(
            p.pattern.removeprefix("(?i)") for group in self.narratives.values() for _, p in group
        )
        self.any_narrative = re.compile(f"(?i){alternation}")

    def prefilter(self) -> tuple[str, str]:
        """Lookaround-free supersets of the exact patterns, for a vectorized first pass (Rust regex).
        Every row an exact pattern accepts is accepted here; the exact pass then removes the extras."""
        def body(term: str) -> str:
            return re.escape(term.lstrip("$")).replace(r"\ ", r"[\s\-_]?")
        narrative = "(?i)" + "|".join(body(t) for terms in self.spec_narratives.values() for t in terms)
        generic = "(?i)" + "|".join(body(t) for t in self.spec_generic) + r"|\$[a-z]"
        return narrative, generic

    def narrative_hits(self, text: str) -> dict[str, list[str]]:
        if not text or not self.any_narrative.search(text):
            return {}
        hits = {}
        for name, group in self.narratives.items():
            found = [term for term, pattern in group if pattern.search(text)]
            if found:
                hits[name] = found
        return hits

    def is_generic_crypto(self, text: str) -> bool:
        return bool(text) and (any(p.search(text) for _, p in self.generic) or bool(CASHTAG.search(text)))


def universe_aliases(cmc_rows: list[dict]) -> pl.DataFrame:
    """A point-in-time listing (rank, name, symbol, slug) in the shape link_tickers expects."""
    return pl.DataFrame(
        {
            "coin_id": [row["slug"] for row in cmc_rows],
            "symbol": [row["symbol"] for row in cmc_rows],
            "name": [row["name"] for row in cmc_rows],
        }
    )


class UniverseLinker:
    """Point-in-time token links. Cashtags and full names match in any case. A bare symbol must be written
    in capitals and must not be a common word, so "etc" or "near" do not link."""

    COMMON_WORDS = {
        "ONE", "ID", "GAS", "SAFE", "CORE", "BEAM", "PEOPLE", "SUN", "MOVE", "ME", "AR", "OM", "IO", "ZK", "T",
        "W", "G", "S", "PRIME", "SUPER", "SAND", "FLOW", "ROSE", "RAY", "JOE", "BIG", "ACE", "TON", "NEAR",
        "KEY", "ARK", "BLUR", "MASK", "DOG", "POL", "NOT", "MEW", "ETC", "OP", "IT", "ON", "GO", "UP", "NFT",
        "USD", "CAKE", "GOLD", "PAX", "BAT", "HOT", "LUNA", "MINA", "JUP", "ORDI", "ENS", "BOME", "CAT", "APE",
    }

    def __init__(self, aliases: pl.DataFrame, ambiguous_symbols: list[str]):
        blocked = {s.upper() for s in ambiguous_symbols} | self.COMMON_WORDS
        self.compiled = []
        for row in aliases.iter_rows(named=True):
            symbol = str(row["symbol"]).strip()
            name = str(row["name"]).strip()
            patterns = [re.compile(rf"(?i)(?<![A-Za-z0-9])\${re.escape(symbol)}(?![A-Za-z0-9])")]
            if len(symbol) >= 3 and symbol.upper() not in blocked:
                patterns.append(re.compile(rf"(?<![A-Za-z0-9$]){re.escape(symbol.upper())}(?![A-Za-z0-9])"))
            if len(name) >= 5 and name.upper() not in blocked:
                patterns.append(re.compile(rf"(?i)(?<![A-Za-z0-9]){re.escape(name)}(?![A-Za-z0-9])"))
            self.compiled.append({"coin_id": row["coin_id"], "symbol": symbol.upper(), "name": name, "patterns": patterns})

    def link(self, text: str) -> list[str]:
        return link_text(text or "", self.compiled)


def quality_flags(text: str, matcher: TermMatcher, coin_ids: list[str]) -> dict:
    """crypto_context: the post is about crypto, not AI or staking in general.
    cashtag_spam: five or more cashtags, the shape of airdrop and shill bots."""
    cashtags = len(CASHTAG.findall(text or ""))
    return {
        "cashtag_count": cashtags,
        "crypto_context": bool(coin_ids) or matcher.is_generic_crypto(text),
        "cashtag_spam": cashtags >= 5,
    }

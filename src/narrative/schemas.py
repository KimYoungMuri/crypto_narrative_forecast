"""Schema for a ranking. Valid JSON is not evidence; citations are checked separately."""

from __future__ import annotations

from pydantic import BaseModel, Field, field_validator, model_validator


class Citation(BaseModel):
    chunk_id: str
    quote: str

    @field_validator("quote")
    @classmethod
    def quote_not_empty(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("quote is empty")
        return value


class Pick(BaseModel):
    asset_alias: str
    rank: int = Field(ge=1)
    score: float = Field(ge=0, le=1)
    reason: str
    citations: list[Citation] = Field(min_length=1)


class RankResponse(BaseModel):
    abstain: bool
    abstain_reason: str | None = None
    picks: list[Pick] = Field(default_factory=list, max_length=3)

    @model_validator(mode="after")
    def abstention_matches_picks(self) -> "RankResponse":
        if self.abstain and self.picks:
            raise ValueError("an abstention cannot include picks")
        if not self.abstain and not self.picks:
            raise ValueError("a non-abstention needs at least one pick")
        if len({pick.asset_alias for pick in self.picks}) != len(self.picks):
            raise ValueError("picks must name distinct candidates")
        if sorted(pick.rank for pick in self.picks) != list(range(1, len(self.picks) + 1)):
            raise ValueError("pick ranks must be consecutive, starting at 1")
        return self


def citation_supports(quote: str, chunk_text: str, asset_aliases: list[str]) -> bool:
    """The quote must be an exact span and must name the asset being claimed."""
    if quote not in chunk_text:
        return False
    lowered = quote.lower()
    return any(alias.lower() in lowered for alias in asset_aliases if alias)


def grounding_ok(response: RankResponse, chunks_by_id: dict[str, str], aliases_for_asset: dict[str, list[str]]) -> bool:
    if response.abstain:
        return True
    if not response.picks:
        return False
    for pick in response.picks:
        aliases = aliases_for_asset.get(pick.asset_alias, [pick.asset_alias])
        supported = False
        for citation in pick.citations:
            text = chunks_by_id.get(citation.chunk_id)
            if text is None or citation.quote not in text:
                return False
            if citation_supports(citation.quote, text, aliases):
                supported = True
        if not supported:
            return False
    return True

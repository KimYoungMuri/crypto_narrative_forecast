"""Replay a frozen decision date. The page reads parquet. It does not call a model."""

from __future__ import annotations

from pathlib import Path

import polars as pl
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
REPLAY = ROOT / "data" / "processed" / "replay"


def _load() -> tuple[pl.DataFrame, pl.DataFrame]:
    narratives = pl.read_parquet(REPLAY / "narratives.parquet")
    picks_path = REPLAY / "picks.parquet"
    picks = pl.read_parquet(picks_path) if picks_path.exists() else pl.DataFrame()
    return narratives, picks


def main() -> None:
    st.set_page_config(page_title="Narrative replay", layout="wide")
    st.title("Narrative replay")
    st.caption("Precomputed artifacts. This screen does not call a model and it does not look ahead of the decision date.")
    if not (REPLAY / "narratives.parquet").exists():
        st.error(
            f"Missing {REPLAY / 'narratives.parquet'}. From the repo root run: python -m narrative.cli build-fixture"
        )
        return
    narratives, picks = _load()
    if narratives.is_empty():
        st.error("The narrative table is empty. Rebuild the fixture before replaying a date.")
        return
    available = [str(value) for value in narratives["decision_date"].to_list()]
    choice = st.selectbox("Decision date", options=available + ["1999-01-01"])
    if choice not in available:
        st.error(f"No replay is stored for {choice}. Choose a date that was frozen before the return was read.")
        return
    row = narratives.filter(pl.col("decision_date").cast(pl.Utf8) == choice).row(0, named=True)
    st.subheader(row["narrative"])
    st.write(
        {
            "source": row["source"],
            "leaders": row["leaders"],
            "laggards": row["laggards"],
            "attention_z": row["attention_z"],
            "novelty": row["novelty"],
            "source_entropy": row["source_entropy"],
            "definitions_sha256": row["definitions_sha256"],
        }
    )
    if row["status"] == "abstain":
        st.warning(f"Abstain: {row['abstain_reason'] or 'the evidence did not support a pick.'}")
        return
    day_picks = picks.filter(pl.col("decision_date").cast(pl.Utf8) == choice) if picks.height else picks
    if day_picks.is_empty():
        st.error("This date has no grounded picks and no abstention record.")
        return
    for pick in day_picks.iter_rows(named=True):
        st.markdown(f"**{pick['rank']}. {pick['asset']}**  \nscore {pick['score']}")
        st.write(pick["reason"])
        st.caption(f"{pick['chunk_id']}: {pick['quote']}")


if __name__ == "__main__":
    main()
else:
    main()

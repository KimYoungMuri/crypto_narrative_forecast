"""The real pilot output: events found on the 2024 corpus, and Polymarket prices up to each decision date.

Nothing on this page is dated after an event's decision date. Forward returns wait for the two-reviewer acceptance.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import polars as pl
import streamlit as st
import yaml

ROOT = Path(__file__).resolve().parents[2]
PILOT = ROOT / "data" / "processed" / "pilot"
POLY = ROOT / "data" / "processed" / "polymarket" / "daily.csv"
RULES = {
    "Proposed: capitals or $, first qualifying spike": "_variant",
    "Frozen rule": "",
}
RANKINGS = {  # per discovery rule: (file, label), the pre-registered model first
    "_variant": [("ranking_llama31-8b_variant.json", "Llama 3.1 8B Instruct, the pre-registered model"),
                 ("ranking_llama31-8b_variant_since7.json", "Llama 3.1 8B, ablation: evidence from 7 days before the onset"),
                 ("ranking_mistral24b_variant.json", "Mistral Small 3.1 24B, exploratory")],
    "": [("ranking_llama31-8b_frozen.json", "Llama 3.1 8B Instruct, the pre-registered model")],
}
CONTRACTS = ["EigenLayer airdrop by June 30?", "Etherfi airdrop by June 30?"]


@st.cache_data
def load(tag: str) -> tuple[pl.DataFrame, dict[str, str]]:
    events = pl.read_parquet(PILOT / f"events{tag}.parquet").sort("t0", "event_id")
    sheet = (PILOT / f"review_sheet{tag}.md").read_text()
    sections = {m.group(1): m.group(2).strip() for m in re.finditer(r"^## (\S+)\n(.*?)(?=^## |\Z)", sheet, re.M | re.S)}
    return events, sections


def review_state() -> dict[str, dict]:
    listed = yaml.safe_load((ROOT / "configs" / "pilot_events.yaml").read_text()).get("events") or []
    return {e["id"]: e for e in listed}


def main() -> None:
    st.set_page_config(page_title="Pilot events", layout="wide")
    st.title("Pilot events, 2024")
    st.caption("Stage 1 on the real corpus (Reddit, news, GitHub). No price or return after a decision date is shown.")
    rule = st.radio("Discovery rule", list(RULES), horizontal=True)
    events, sections = load(RULES[rule])
    window = st.radio("Window", ["restaking-2024-03", "ai-agents-2024-11"], horizontal=True)
    rows = events.filter(pl.col("window") == window)
    enough = st.toggle("Only events with at least 4 laggards", value=True)
    if enough:
        rows = rows.filter(pl.col("laggards").list.len() >= 4)
    a, b, c = st.columns(3)
    a.metric("Events in the window", events.filter(pl.col("window") == window).height)
    b.metric("Shown", rows.height)
    c.metric("Accepted by two reviewers", sum(1 for e in review_state().values() if e.get("accepted") and len(set(e.get("accepted_by") or [])) >= 2))
    if rows.is_empty():
        st.info("No event under this rule and filter.")
        return
    labels = [f"{r['t0']}  ·  {', '.join(r['terms'][:4])}  ({r['event_id'].split(':')[1]})" for r in rows.iter_rows(named=True)]
    pick = st.selectbox("Event", range(rows.height), format_func=lambda i: labels[i])
    event = rows.row(pick, named=True)
    review = review_state().get(event["event_id"], {})
    left, right = st.columns([3, 2])
    with left:
        st.subheader(", ".join(event["terms"][:6]))
        st.write(f"Onset {event['t0']}, decision {event['td']}. {event['spike_count']} posts on the onset day, {event['n_docs']} in the cluster.")
        if review:
            st.write(f"Review: {'accepted' if review.get('accepted') else 'not accepted'}. First read: {review.get('first_read') or 'none'}.")
        st.markdown(sections.get(event["event_id"], "No review-sheet entry."))
    with right:
        st.markdown("**Leaders** (already moved by the decision date)")
        st.write(", ".join(event["leaders"]) or "none")
        st.markdown(f"**Laggards** ({len(event['laggards'])}), the set a model would rank")
        st.write(", ".join(event["laggards"]) or "none")
        for ranking_file, model_note in RANKINGS.get(RULES[rule], []):
            if not (PILOT / ranking_file).exists():
                continue
            ranked = {e["event_id"]: e for e in json.loads((PILOT / ranking_file).read_text())["events"]}.get(event["event_id"])
            if not ranked:
                continue
            st.markdown(f"**{model_note}**: {ranked['status'].replace('_', ' ')}")
            if ranked.get("error"):
                st.caption(ranked["error"].splitlines()[0][:160])
            if ranked.get("abstain_reason"):
                st.caption(f"Abstained: {ranked['abstain_reason']}")
            for p in ranked["picks"]:
                st.markdown(f"{p['rank']}. **{p['asset_alias']}**: {p['reason']}")
                for c in p["citations"][:2]:
                    st.caption(f"{c['chunk_id']}: \"{c['quote']}\"")
        if POLY.exists() and window.startswith("restaking"):
            st.markdown("**Polymarket, Yes price up to the decision date**")
            prices = (
                pl.read_csv(POLY, try_parse_dates=True, schema_overrides={"token": pl.Utf8, "market_id": pl.Utf8})
                .filter(pl.col("question").is_in(CONTRACTS) & (pl.col("outcome") == "Yes") & (pl.col("day") <= event["td"]))
                .pivot(on="question", index="day", values="close")
                .sort("day")
            )
            if prices.height:
                st.line_chart(prices.to_pandas().set_index("day"))
            else:
                st.caption("Neither contract had traded by this decision date.")


main()

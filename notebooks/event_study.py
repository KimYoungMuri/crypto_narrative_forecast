"""Print the synthetic fixture and the checked-in pilot return tables.

This is the analysis notebook as a script so it runs without a Jupyter kernel.
The fixture block is synthetic. The pilot block reads the evaluation CSVs that
the report tables come from.
"""

from __future__ import annotations

import csv
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SUMMARY = ROOT / "data" / "processed" / "replay" / "summary.json"
PILOT = ROOT / "data" / "processed" / "pilot"
ONSET = PILOT / "evaluation_host_llama_onset_z21.csv"
FORMATION = PILOT / "evaluation_host_llama_november_reviewed.csv"
MISTRAL = PILOT / "evaluation_host_mistral_onset_z21.csv"


def _rows(path: Path) -> list[dict[str, str]]:
    with path.open(newline="") as handle:
        return list(csv.DictReader(handle))


def ordinary_percent(log_return: str) -> float | None:
    """CSV cells are log returns. The report tables use ordinary percent."""
    if log_return is None or log_return == "":
        return None
    return (math.exp(float(log_return)) - 1.0) * 100.0


def pilot_rows() -> dict[str, list[dict[str, str]]]:
    missing = [path.name for path in (ONSET, FORMATION, MISTRAL) if not path.exists()]
    if missing:
        raise FileNotFoundError("missing pilot evaluation files: " + ", ".join(missing))
    return {"onset": _rows(ONSET), "formation": _rows(FORMATION), "mistral": _rows(MISTRAL)}


def _fmt(log_return: str) -> str:
    percent = ordinary_percent(log_return)
    if percent is None:
        return "abstain"
    return f"{percent:+.1f}%"


def print_pilot(rows: dict[str, list[dict[str, str]]]) -> None:
    print("pilot source: data/processed/pilot/evaluation_host_llama_onset_z21.csv")
    print("label: exploratory, two accepted events, not a significance claim")
    print(f"{'event':<28} {'h':>3} {'picks':<22} {'llama':>8} {'random':>8} {'excess log':>11}")
    for row in rows["onset"]:
        print(
            f"{row['event_id']:<28} {row['horizon']:>3} {row['picks']:<22} "
            f"{_fmt(row['book']):>8} {_fmt(row['random_baseline']):>8} {float(row['excess']):>11.4f}"
        )
    print("formation screen, November only:")
    for row in rows["formation"]:
        print(
            f"{row['event_id']:<28} {row['horizon']:>3} {row['picks']:<22} "
            f"{_fmt(row['book']):>8} {_fmt(row['random_baseline']):>8} {float(row['excess']):>11.4f}"
        )
    abstained = sum(1 for row in rows["mistral"] if row["status"] == "abstain")
    print(f"mistral onset rows: {len(rows['mistral'])}, abstain: {abstained}")


def print_fixture() -> None:
    if not SUMMARY.exists():
        raise SystemExit("Run python -m narrative.cli build-fixture first.")
    summary = json.loads(SUMMARY.read_text())
    print("fixture source:", summary["source"])
    print("definitions:", summary["definitions_sha256"])
    print("status:", summary["status"])
    print("leaders:", ", ".join(summary["leaders"]))
    print("laggards:", ", ".join(summary["laggards"]))
    print("bootstrap:", summary["bootstrap"]["label"], "mean interval", summary["bootstrap"])
    print(
        "RQ3:",
        summary["rq3"]["label"],
        "attention",
        round(summary["rq3"]["attention_coef"], 4),
        "novelty",
        round(summary["rq3"]["novelty_coef"], 4),
        "leader",
        round(summary["rq3"]["leader_coef"], 4),
    )
    print("constraints:", summary["constraint_pass"])


def main() -> None:
    print_fixture()
    print()
    print_pilot(pilot_rows())


if __name__ == "__main__":
    main()

"""Read the fixture summary and print the descriptive event-study and RQ3 fit.

This is the analysis notebook as a script so it runs without a Jupyter kernel.
The numbers come from the synthetic fixture. They are not the pre-registered cell.
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SUMMARY = ROOT / "data" / "processed" / "replay" / "summary.json"


def main() -> None:
    if not SUMMARY.exists():
        raise SystemExit("Run python -m narrative.cli build-fixture first.")
    summary = json.loads(SUMMARY.read_text())
    print("source:", summary["source"])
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


if __name__ == "__main__":
    main()

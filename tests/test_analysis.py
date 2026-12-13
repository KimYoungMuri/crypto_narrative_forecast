"""The analysis script reads the checked-in pilot CSVs and does not invent a row."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_pilot_table_matches_the_march_week():
    sys.path.insert(0, str(ROOT / "notebooks"))
    import event_study

    rows = event_study.pilot_rows()
    march = [row for row in rows["onset"] if row["event_id"].startswith("restaking") and row["horizon"] == "7"]
    assert len(march) == 1
    assert march[0]["picks"] == "pepe,floki,solana"
    assert abs(float(march[0]["excess"]) - 0.11558800519977164) < 1e-12
    # Ordinary percent of that log return is the +55.7% in the report.
    assert abs(event_study.ordinary_percent(march[0]["book"]) - 55.7) < 0.15
    assert all(row["status"] == "abstain" for row in rows["mistral"])


def test_analysis_script_exits_clean():
    result = subprocess.run([sys.executable, str(ROOT / "notebooks" / "event_study.py")], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert "pepe,floki,solana" in result.stdout
    assert "abstain: 6" in result.stdout

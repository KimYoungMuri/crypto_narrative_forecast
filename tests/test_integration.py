"""Integration tests: the pipeline end to end on the synthetic fixture, and failure paths of the model client."""

from __future__ import annotations

import json
import socket
import subprocess
import sys
from pathlib import Path
from urllib.error import URLError

import polars as pl
import pytest

from narrative.fixture import build_replay
from narrative.rank import OpenAICompatibleClient, StubRanker, parse_rank, rank_candidates

ROOT = Path(__file__).resolve().parents[1]


def test_fixture_builds_every_artifact_the_demo_reads(tmp_path):
    """discover -> screen -> retrieve -> rank (stub) -> evaluate, written to a temp folder."""
    summary = build_replay(tmp_path)
    for name in ("narratives.parquet", "picks.parquet", "evidence.parquet", "summary.json"):
        assert (tmp_path / name).exists(), name
    narratives = pl.read_parquet(tmp_path / "narratives.parquet")
    assert set(narratives["status"].to_list()) >= {"grounded", "abstain"}
    assert summary["definitions_sha256"] == json.loads((tmp_path / "summary.json").read_text())["definitions_sha256"]


def test_fixture_matches_the_checked_in_replay(tmp_path):
    """The checked-in demo data is exactly what the code produces."""
    build_replay(tmp_path)
    for name in ("narratives.parquet", "picks.parquet"):
        fresh = pl.read_parquet(tmp_path / name)
        stored = pl.read_parquet(ROOT / "data" / "processed" / "replay" / name)
        assert fresh.equals(stored), name


def test_cli_rejects_an_unknown_command():
    result = subprocess.run([sys.executable, "-m", "narrative.cli", "no-such-command"], capture_output=True, text=True,
                            cwd=ROOT, env={"PYTHONPATH": str(ROOT / "src"), "PATH": ""})
    assert result.returncode == 2
    assert "invalid choice" in result.stderr


def _closed_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_model_server_down_raises_a_connection_error():
    """Service failure: nothing listens on the port. The client raises; run_ranking.py records it as status error."""
    client = OpenAICompatibleClient("any-model", base_url=f"http://127.0.0.1:{_closed_port()}/v1", timeout=2)
    with pytest.raises(URLError):
        client.complete([{"role": "user", "content": "hi"}])


@pytest.mark.parametrize("raw", ["not json", "{}", '{"abstain": "maybe"}'])
def test_malformed_model_output_is_a_parse_error_not_a_crash(raw):
    parsed, error = parse_rank(raw)
    assert parsed is None and error


class _AlwaysBad:
    def complete(self, messages):
        return "not json"


def test_two_bad_answers_end_as_failed_not_abstain():
    out = rank_candidates([{"role": "user", "content": "rank"}], _AlwaysBad(), {}, {"AAA": ["AAA"]})
    assert out["status"] == "failed" and out["error"]


def test_stub_ranker_is_available_for_offline_runs():
    assert hasattr(StubRanker, "complete")

"""Regression checks for the published pilot report snapshot."""

import importlib.util
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("render_pilot_report", ROOT / "scripts/render_pilot_report.py")
renderer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(renderer)


def test_render_matches_published_template():
    # The template is the preserved published snapshot, including rounding.
    assert renderer.render().encode("utf-8") == renderer.TEMPLATE.read_bytes()


def test_changed_results_rejected(tmp_path, monkeypatch):
    import shutil

    shutil.copytree(ROOT / "configs", tmp_path / "configs")
    shutil.copytree(ROOT / "data/processed/pilot", tmp_path / "data/processed/pilot")
    shutil.copytree(ROOT / "scripts/templates", tmp_path / "scripts/templates")
    with (tmp_path / "data/processed/pilot/pre_post_onset_z21.csv").open("a") as file:
        file.write("\n")
    monkeypatch.setattr(renderer, "ROOT", tmp_path)
    monkeypatch.setattr(renderer, "DATA", tmp_path / "data/processed/pilot")
    with pytest.raises(ValueError, match="Pilot results changed"):
        renderer.render()

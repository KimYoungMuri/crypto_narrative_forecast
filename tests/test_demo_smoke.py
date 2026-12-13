"""Demo smoke tests. Streamlit runs each page headless, with no browser and no model."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
APP = str(ROOT / "demo" / "app.py")
PILOT_PAGE = str(ROOT / "demo" / "pages" / "1_Pilot_events.py")
SAMPLES = json.loads((ROOT / "demo" / "sample_inputs.json").read_text())


def _run(path: str) -> AppTest:
    app = AppTest.from_file(path, default_timeout=60).run()
    assert not app.exception, app.exception
    return app


def test_replay_page_loads_with_a_date_box():
    app = _run(APP)
    assert [box.label for box in app.selectbox] == ["Decision date"]


@pytest.mark.parametrize("sample", SAMPLES["replay_page"]["inputs"], ids=lambda s: s["decision_date"])
def test_replay_page_sample_inputs(sample):
    app = _run(APP)
    app.selectbox[0].select(sample["decision_date"]).run()
    assert not app.exception
    shown = " ".join(e.value for e in [*app.markdown, *app.warning, *app.error])
    if sample["decision_date"] == "1999-01-01":
        assert "No replay is stored for 1999-01-01" in shown
    elif sample["decision_date"] == "2024-04-02":
        assert "Abstain" in shown
    else:
        assert "1. DDD" in shown and not app.error


def test_replay_page_reports_a_missing_fixture(tmp_path, monkeypatch):
    """Invalid state: no fixture on disk. The page shows the fix, not a traceback."""
    import shutil

    copy = tmp_path / "demo"
    shutil.copytree(ROOT / "demo", copy)
    app = AppTest.from_file(str(copy / "app.py"), default_timeout=60).run()
    assert not app.exception
    assert any("build-fixture" in e.value for e in app.error)


def test_pilot_events_page_loads_real_events():
    app = _run(PILOT_PAGE)
    metrics = {m.label: m.value for m in app.metric}
    assert int(metrics["Accepted by two reviewers"]) == 2
    assert int(metrics["Events in the window"]) > 0


def test_pilot_events_page_every_rule_and_window():
    app = _run(PILOT_PAGE)
    for rule in app.radio[0].options:
        for window in app.radio[1].options:
            app.radio[0].set_value(rule)
            app.radio[1].set_value(window)
            app.toggle[0].set_value(False)
            app.run()
            assert not app.exception, (rule, window, app.exception)

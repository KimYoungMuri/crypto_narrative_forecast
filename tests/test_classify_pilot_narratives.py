import importlib.util
import json
from pathlib import Path
from unittest.mock import patch

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/classify_pilot_narratives.py"
spec = importlib.util.spec_from_file_location("classify_pilot_narratives", SCRIPT)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def test_samples_and_model_prompt_exclude_human_labels(tmp_path):
    sheet = tmp_path / "review.md"
    sheet.write_text("## event:1\n- sample posts on t0:\n    - [reddit] Rally in meme coins\n## event:2\n    - [gdelt] Other news\n")
    samples = module.read_samples(sheet)
    assert samples["event:1"] == ["[reddit] Rally in meme coins"]
    payload = {"choices": [{"message": {"content": json.dumps({"classification": "coherent", "narrative": "Meme rally", "price_implication": "Prices rise", "reason": "Shared theme", "supporting_samples": [1]})}}]}

    class Response:
        def __enter__(self):
            return self
        def __exit__(self, *args):
            pass
        def read(self):
            return json.dumps(payload).encode()

    with patch.object(module.request, "urlopen", return_value=Response()) as call:
        result = module.classify({"id": "event:1", "terms": "meme", "accepted": True, "first_read": "private review"}, samples["event:1"], "mistral", "http://localhost/v1", 10)
    assert result["classification"] == "coherent"
    sent = json.loads(call.call_args.args[0].data)
    assert sent["model"] == "mistral"
    assert "private review" not in sent["messages"][0]["content"]
    payload["choices"][0]["message"]["content"] = json.dumps({"classification": "coherent", "narrative": "x", "price_implication": "x", "reason": "x", "supporting_samples": [2]})
    with patch.object(module.request, "urlopen", return_value=Response()), pytest.raises(ValueError, match="nonexistent"):
        module.classify({"id": "event:1"}, samples["event:1"], "mistral", "http://localhost/v1", 10)


def test_preserves_yaml_and_human_review():
    import yaml
    source = '# comment\nevents:\n  - id: "event:1"\n    accepted: true\n    first_read: note\n  - id: "event:2"\n    accepted: false\n'
    output = module.add_reviews(source, {"event:1": {"llama": {"classification": "coherent"}}, "event:2": {"mistral": {"classification": "uncertain"}}})
    data = yaml.safe_load(output)
    assert output.startswith('# comment\n')
    assert data['events'][0]['accepted'] is True
    assert data['events'][0]['first_read'] == 'note'
    assert data['events'][0]['llm_classifications']['llama']['classification'] == 'coherent'
    assert data['events'][1]['llm_classifications']['mistral']['classification'] == 'uncertain'


def test_collection_windows_are_not_events():
    source = 'collection_windows:\n  - id: window-1\n    start: 2024-01-01\nevents:\n  - id: "event:1"\n    accepted: true\n'
    output = module.add_reviews(source, {"event:1": {"llama": {"classification": "coherent"}}})
    assert '  - id: window-1\n    start:' in output
    assert 'llm_classifications:' in output


def test_rerun_published_events_to_separate_yaml(tmp_path, monkeypatch, capsys):
    import yaml

    root = SCRIPT.parent.parent
    published = root / "configs/pilot_events.yaml"
    original = published.read_bytes()
    output = tmp_path / "replay" / "pilot_events.yaml"
    calls = []

    def fake_classify(event, samples, model, base_url, timeout):
        calls.append((event["id"], model))
        assert samples
        return {"classification": "uncertain", "narrative": "", "price_implication": "",
                "reason": "Test response", "supporting_samples": []}

    monkeypatch.setattr(module, "classify", fake_classify)
    monkeypatch.setattr("sys.argv", [str(SCRIPT), "--output", str(output)])
    module.main()

    assert len(set(calls)) == len(calls) == 22
    assert published.read_bytes() == original
    assert output.with_suffix(".checkpoint.json").is_file()
    source_events = yaml.safe_load(original)["events"]
    rerun_events = yaml.safe_load(output.read_bytes())["events"]
    for source, rerun in zip(source_events, rerun_events, strict=True):
        source.pop("llm_classifications")
        reviews = rerun.pop("llm_classifications")
        assert source == rerun
        assert set(reviews) == {"llama", "mistral"}
        assert all(review["reason"] == "Test response" for review in reviews.values())
    assert "/22 labels match the published run" in capsys.readouterr().out

    with pytest.raises(SystemExit):
        module.main()
    assert len(calls) == 22

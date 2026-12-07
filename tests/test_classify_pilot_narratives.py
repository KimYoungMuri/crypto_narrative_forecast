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

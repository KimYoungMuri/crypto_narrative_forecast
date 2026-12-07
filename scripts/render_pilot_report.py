"""Render the pilot report from its presentation template and saved results.

Run from the repository root with: python scripts/render_pilot_report.py

The template contains the narrative interpretation. Review it if the saved
results change; the renderer checks a fingerprint to prevent stale prose.
"""
from pathlib import Path
import argparse
import csv
import html
import hashlib
import re

import yaml

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / "scripts/templates/pilot_report.html"
OUTPUT = ROOT / "final_results/pilot_report.html"
DATA = ROOT / "data/processed/pilot"


def percent(numerator, denominator, decimals=1):
    return f"{100 * numerator / denominator:.{decimals}f}%" if denominator else "0.0%"


def scores(events, model):
    positives = [e for e in events if e.get("accepted") is True]
    kept = [e for e in events if model is None or e["llm_classifications"][model]["classification"] == "coherent"]
    tp = sum(e.get("accepted") is True for e in kept)
    fp, fn = len(kept) - tp, len(positives) - tp
    return len(kept), tp, fp, fn, percent(tp, len(kept)), percent(tp, len(positives), 0), percent(2 * tp, 2 * tp + fp + fn)


def event_rows(events):
    rows = []
    for event in events:
        columns = [event["first_read"], "Accepted" if event.get("accepted") is True else "Not accepted"]
        columns.extend(event["llm_classifications"][model]["classification"].capitalize() for model in ("llama", "mistral"))
        rows.append('<tr><th scope="row">' + html.escape(event["id"]) + '</th>' + ''.join('<td>' + html.escape(str(c)) + '</td>' for c in columns) + '</tr>')
    rows.append('<tr><th scope="row">F1 score</th><td></td><td></td><td>' + scores(events, "llama")[-1] + '</td><td>' + scores(events, "mistral")[-1] + '</td></tr>')
    return ''.join(rows)


def filter_rows(events):
    rows = []
    for label, model in (("No LLM filter", None), ("Llama: keep coherent", "llama"), ("Mistral: keep coherent", "mistral")):
        rows.append('<tr><th scope="row">' + label + '</th>' + ''.join('<td>' + str(value) + '</td>' for value in scores(events, model)) + '</tr>')
    return ''.join(rows)


def render():
    text = TEMPLATE.read_text(encoding="utf-8")
    inputs = ["evaluation_host_llama_onset_z21.csv", "evaluation_host_llama_november_reviewed.csv", "evaluation_host_mistral_onset_z21.csv", "all_candidates_baseline.csv", "pre_post_onset_z21.csv", "ranking_host_llama_onset_z21.json", "ranking_host_mistral_onset_z21.json", "ranking_host_llama_november_reviewed.json", "onset_z21_audit.json"]
    # Narrative passages contain conclusions about these particular results.
    # Refuse to silently render those conclusions if the underlying data changes.
    fingerprint = hashlib.sha256()
    for path in [ROOT / "configs/pilot_events.yaml", *(DATA / name for name in inputs)]:
        fingerprint.update(path.read_bytes())
    expected = (ROOT / "scripts/templates/pilot_report.sha256").read_text().strip()
    if fingerprint.hexdigest() != expected:
        raise ValueError("Pilot results changed; review the template's narrative and update its fingerprint before rendering")
    events = yaml.safe_load((ROOT / "configs/pilot_events.yaml").read_text(encoding="utf-8"))["events"]
    for heading, rows in (("Event-level results", event_rows(events)), ("Did filtering help, and which model did better?", filter_rows(events))):
        pattern = r'(<h3>' + re.escape(heading) + r'</h3>.*?<tbody>)(.*?)(</tbody>)'
        match = re.search(pattern, text, flags=re.DOTALL)
        if not match:
            raise ValueError(f"Template table missing: {heading}")
        text = text[:match.start(2)] + rows + text[match.end(2):]
    with (ROOT / "data/processed/pilot/pre_post_onset_z21.csv").open(newline="", encoding="utf-8") as source:
        rows = list(csv.DictReader(source))
    names = {"restaking-2024-03:108": "March", "ai-agents-2024-11:142": "November"}
    pre_post = []
    for row in rows:
        label = names[row["event_id"]] + " · " + row["group"]
        values = (f'{float(row[key]):.2f}%' for key in ("pre_trade", "day_1", "day_7", "day_28"))
        pre_post.append('<tr><th scope="row">' + label + '</th>' + ''.join('<td>' + value + '</td>' for value in values) + '</tr>')
    pattern = r'(<th scope="col">Case and group</th>.*?<tbody>\n).*?(</tbody>)'
    match = re.search(pattern, text, flags=re.DOTALL)
    if not match:
        raise ValueError("Template pre/post table missing")
    text = text[:match.start()] + match.group(1) + '\n'.join(pre_post) + '\n' + match.group(2) + text[match.end():]
    # Return tables and chart preserve the published rounded figures in the
    # template. The fingerprint above prevents reuse with different inputs.
    return text


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT,
                        help="output path (default: final_results/pilot_report.html)")
    parser.add_argument("--check", action="store_true",
                        help="check that the output matches without writing it")
    args = parser.parse_args()
    result = render().encode("utf-8")
    if args.check:
        if not args.output.is_file() or args.output.read_bytes() != result:
            parser.exit(1, f"Report is missing or out of date: {args.output}\n")
        print(f"Report is up to date: {args.output}")
    else:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_bytes(result)
        print(f"Wrote {args.output}")


if __name__ == "__main__":
    main()

# Pilot calculations

The report uses saved model rankings and evaluations. The tracked files in
`data/raw/pilot_recovery` are a partial snapshot for the two reported cases,
not the original full historical universe or text corpus. They include price
bars, symbol mappings, the volume universe, fixed event tables, and fixed-case
posts and embeddings. The model weights are not included.

Install the project and embedding dependencies in a workspace environment:

```bash
python3 -m venv .venv/pilot
.venv/pilot/bin/pip install -e '.[embed,dev]'
```

With the saved event tables and rankings, the calculations below need no LLM
server. They write the tracked CSVs and audit in the checkout, so run them in
a disposable copy if you need to preserve the published files:

```bash
.venv/pilot/bin/python scripts/build_onset_zscore_pilot.py
.venv/pilot/bin/python scripts/pilot_all_candidates.py
.venv/pilot/bin/python scripts/pilot_pre_post_returns.py
```

To rerun rankings, install or access an OpenAI-compatible LLM server and the
Llama 3.1 8B Instruct Q5_K_M and Mistral 7B Instruct v0.2 Q4_K_M models. Use a
16,384-token context and temperature zero; the embedding model named in
`configs/frozen_definitions.yaml` must also be available. See
`docs/local_mistral.md` for the Mistral invocation. Use new output tags to
avoid overwriting saved rankings. `scripts/run_ranking.py --help` and
`scripts/run_evaluation.py --help` describe the input directory and event
selection options. The original Llama run did not save the complete prompt,
so a rerun is not guaranteed to reproduce its model response.

`scripts/classify_pilot_narratives.py` makes the coherence classifications.
It intentionally refuses to overwrite classifications in the input YAML; use
an unclassified copy of the event configuration and a separate checkpoint to
rerun it. Its default model aliases require a running compatible server.

`scripts/build_fixed_pilot.py` can rebuild the candidate tables from raw text
archives, but the complete original archives are not included. The fixed-case
snapshot supports the later screening, ranking and evaluation stages; it is
not a complete recreation of original data collection.

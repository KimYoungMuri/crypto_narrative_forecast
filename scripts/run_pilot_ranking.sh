#!/bin/sh
# The pre-registered Stage 3 run on a Mac with Ollama: Llama 3.1 8B Instruct, fp16, 16k context, temperature 0.
# Ranks the events of both discovery rules, plus the evidence-recency ablation on the variant rule, and writes the
# grounding sheets. Reads no forward return.
set -e
cd "$(dirname "$0")/.."
printf 'FROM llama3.1:8b-instruct-fp16\nPARAMETER num_ctx 16384\nPARAMETER temperature 0\n' > /tmp/Modelfile.llama31-16k
ollama create llama31-8b-16k -f /tmp/Modelfile.llama31-16k
PY=.venv/bin/python
$PY scripts/run_ranking.py --model llama31-8b-16k --tag llama31-8b_variant --events-tag _variant
$PY scripts/run_ranking.py --model llama31-8b-16k --tag llama31-8b_frozen
$PY scripts/run_ranking.py --model llama31-8b-16k --tag llama31-8b_variant_since7 --events-tag _variant --since-days 7
$PY scripts/grounding_sheet.py --tag llama31-8b_variant --events-tag _variant
$PY scripts/grounding_sheet.py --tag llama31-8b_frozen
$PY scripts/grounding_sheet.py --tag llama31-8b_variant_since7 --events-tag _variant
rm -f data/processed/pilot/ranking_*.partial.json

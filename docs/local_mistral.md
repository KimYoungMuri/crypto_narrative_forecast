# Local Mistral ranking

The existing `scripts/run_ranking.py` supports any OpenAI-compatible endpoint. For the CPU pilot use Mistral 7B Instruct v0.2 Q4_K_M, with a 16,384-token context and temperature 0. Its exact training cutoff is not documented; it was released before the 2024 cases. The model weights and Ollama runtime under `.ollama/` are local, ignored data and must be retained or installed separately.

Install the project and embedding dependencies into a workspace environment. On a CPU-only machine, one option is:

```bash
UV_CACHE_DIR=.uv-cache uv pip install --python .venv/pilot/bin/python '.[embed]' --extra-index-url https://download.pytorch.org/whl/cpu --index-strategy unsafe-best-match
```

Create `.venv/pilot` in the workspace first if needed. Never use `/tmp` for an environment or dependency cache. The embedding model must be cached locally or downloaded on first use. For the restored cache, set `HF_HOME=.uv-cache/huggingface`; add `HF_HUB_OFFLINE=1` when the model is already present and network access is not wanted.

Start `.ollama/serve.sh` from the repository root if the server is down, and leave it running. Register the reusable model alias once:

```bash
.ollama/runtime/bin/ollama create mistral-v02-pilot-16k -f configs/Modelfile.mistral-7b-pilot
```

For the two restored onset-screen cases, with their saved inputs in `data/raw/pilot_recovery`, run:

```bash
HF_HOME=.uv-cache/huggingface HF_HUB_OFFLINE=1 TOKENIZERS_PARALLELISM=false PYTHONPATH=src .venv/pilot/bin/python scripts/run_ranking.py --data-dir data/raw/pilot_recovery --events-tag _fixed_onset_z21 --model mistral-v02-pilot-16k --tag host_mistral_onset_z21 --budget-chars 10000 --event restaking-2024-03:108 --event ai-agents-2024-11:142 --save-inputs data/raw/pilot_recovery/mistral_onset_inputs
PYTHONPATH=src .venv/pilot/bin/python scripts/run_evaluation.py --data-dir data/raw/pilot_recovery --events-tag _fixed_onset_z21 --tag host_mistral_onset_z21
```

Use a new tag to preserve previous results. For other runs choose the appropriate event file, corpus and `--event` filters. Input data and model files are ignored by Git; archive them separately along with outputs when reproducibility matters. Automatic quote validation checks text and asset references, not whether a quote supports the reasoning; inspect citations. The original Llama run did not save the complete prompt, so matching input files and retrieval settings alone does not prove that every passage was identical.

`--save-inputs` saves each initial prompt and its passages before inference; any validation retry adds a follow-up message that is not captured. Add `--prepare-only` to inspect inputs without calling the model or overwriting ranking results. Snapshots may contain archived text; retain them with the corresponding run.

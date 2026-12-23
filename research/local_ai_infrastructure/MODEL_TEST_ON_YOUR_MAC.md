# Model Test on Your Mac

Use the **M4 Pro with 48 GB**. The M3 Pro with 36 GB can run it too, but slower.

1. Install Ollama from https://ollama.com/download and open it. Close other large programs, and connect the power cable.
2. In Terminal, get DALIL's test version:
   ```
   git clone -b claude/modest-fermi-xqxo47 https://github.com/YourFavLittyGeek/Meta dalil-test
   cd dalil-test
   curl -LsSf https://astral.sh/uv/install.sh | sh
   source ~/.local/bin/env
   uv venv .venv --python 3.12
   uv pip install --python .venv/bin/python -r requirements.lock.txt
   uv pip install --python .venv/bin/python --no-deps -e .
   ```
3. Download the present model and the main candidate (22 GB):
   ```
   ollama pull qwen3.5:9b
   ollama pull gemma4:26b-a4b-it-qat
   ```
4. Start the test. The first model is the one that the others are compared with:
   ```
   caffeinate -i .venv/bin/python research/local_ai_infrastructure/benchmark/model_test.py qwen3.5:9b gemma4:26b-a4b-it-qat
   ```
5. Copy the table at the end. Everything is also saved in `dalil-model-test/result.json` in your home folder.

Later, if wanted: `medgemma2:26b` (18.7 GB, read its licence first) and `gemma4:12b-it-qat` (7.2 GB). Remove a model with `ollama rm NAME`.

## What it measures

Each model extracts about 90 numbers from 10 open-access trials with DALIL's own prompts and checks. The publisher's XML gives the right answers.

| Column | Meaning |
| --- | --- |
| right | The number is correct |
| +checks ok | Correct, and DALIL's checks accept it |
| missed | "Not reported" although it is there |
| wrong | Another number |
| **wrong+checks ok** | **Wrong, but no check notices. The most important column** |
| invented | An answer to a question from another paper |

## Limits

This is a first selection, not the full test in `BENCHMARK_AND_VALIDATION_PLAN.md`. It covers simple tables only, no scans and no numbers from
running text. Its questions name the row and column, which is easier than real extraction. The program was tried with a **pretend model**
only, not with a real one and not on a Mac.

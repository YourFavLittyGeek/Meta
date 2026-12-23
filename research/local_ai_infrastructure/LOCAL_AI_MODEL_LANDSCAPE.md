# Local AI Model Landscape

Checked on 2026-12-23. Sizes were read from the Ollama registry manifests, licences and parameter counts from the Hugging Face API, and
context lengths from the model cards. Scores are **the makers' own** unless stated. **No language model was run for this study**, so
nothing here shows how well a model extracts data from DALIL's papers. That test is in `BENCHMARK_AND_VALIDATION_PLAN.md`.

The brief's candidates are mostly from 2025. Newer models that fit the same computer have replaced them.

## A. Reasoning models

"KV" is the memory for the context, calculated from each model's `config.json` at 16 bits, for one request.

| Model (Ollama tag) | Licence | Parameters | Format | Download | KV at 32k / 64k tokens | Max. context | Verdict |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **`gemma4:26b-a4b-it-qat`** | Apache-2.0 | 25.2B, 3.8B active | GGUF Q4_0, trained for 4 bits | 15.6 GB | 1.0 / 1.6 GiB | 256K | **First choice to test for 32 GB** |
| **`gemma4:12b-it-qat`** | Apache-2.0 | 12.0B | GGUF Q4_0, trained for 4 bits | 7.2 GB | 1.1 / 1.6 GiB | 256K | **First choice for 16-24 GB** |
| `medgemma2:26b` | HAI-DEF terms | 25.2B, 3.8B active | GGUF Q4_K_M | 18.7 GB | as Gemma 4 26B | 128K validated | Best medical challenger |
| `medgemma2:e4b` | HAI-DEF terms | 8.0B | GGUF Q4_K_M | 6.6 GB | 0.5 / 1.0 GiB | 128K | Challenger for small computers |
| `qwen3.8:27b` | Apache-2.0 | 27.8B dense | GGUF Q4_K_M | 17.7 GB | 2.0 / 4.0 GiB | 256K | Strongest scores that fit, but slow |
| `qwen3.5:9b` (in DALIL) | Apache-2.0 | 9.7B | GGUF Q4_K_M | 6.6 GB | 1.0 / 2.0 GiB | 256K | Baseline |
| `gemma4:e4b` (in DALIL) | Apache-2.0 | 8B | GGUF Q4_K_M | 6.6 GB | 0.5 / 1.0 GiB | 128K | The 12B scores far higher at a similar size |
| `gpt-oss:20b` (in DALIL) | Apache-2.0 | 20.9B MoE | GGUF MXFP4 | 13.8 GB | 0.8 / 1.5 GiB | 128K | Text only. Baseline |
| `granite4.2:8b` | Apache-2.0 | 8.8B | GGUF Q4_K_M | 5.4 GB | 5.0 / 10.0 GiB | 128K | Good instruction scores, heavy context |
| `qwen3:8b` (in the brief) | Apache-2.0 | 8.2B | GGUF Q4_K_M | 5.2 GB | 4.5 / 9.0 GiB | 40K | Superseded |
| `llama3.1:8b` (in DALIL) | Llama licence | 8.0B | GGUF Q4_K_M | 4.9 GB | not calculated | 128K | From 2024. Stop using it as the default in `.env` |
| `qwen4:35b-a3b` | Apache-2.0 | 56.8B stored, 3B active | GGUF Q4_K_M | 37.0 GB | not calculated | 1M | Does not fit: a tester measured about 24 GiB of locked memory [1] |
| `mistral-5-nano` | other | 95B, 7B active | GGUF Q4_K_M | 53.0 GB | - | 1M | Does not fit |

Llama has no newer small general model than 3.x and 4. DeepSeek's distilled models (`deepseek-r1:8b`, `:14b`) are 2025 models built on
Qwen, and its V4 models are far too large.

### Published scores

| Test | Gemma 4 26B | Gemma 4 12B | Gemma 4 E4B | Qwen 3.8 27B | Granite 4.2 8B |
| --- | --- | --- | --- | --- | --- |
| MMLU-Pro (knowledge) | 82.6 | 77.2 | 69.4 | not given | 74.0 |
| GPQA Diamond (science) | 82.3 | 78.8 | 58.6 | 89.2 | 64.1 (listed as GPQA) |
| IFBench (following instructions) | not given | not given | not given | 79.5 | 79.3 |
| MRCR, 8 needles in 128k (long text) | 44.1 | 43.4 | 25.4 | not given | not given |

Do not compare across makers: the settings differ. These scores are for unquantized models, mostly with thinking on. **DALIL turns thinking
off** (`screener.py:217`), so expect less.

MedGemma 2 compared with the Gemma 4 it is built on, from Google's card [2]:

| Test | MedGemma 2 26B | Gemma 4 26B | MedGemma 2 E4B | Gemma 4 E4B |
| --- | --- | --- | --- | --- |
| Answers grounded in a given clinical text | 95.6 | 90.8 | 94.8 | 85.2 |
| Medical calculations | 72.8 | 66.2 | 59.1 | 37.9 |
| Lab reports (PDF) to JSON, set 3, macro F1 | not given | not given | 85.0 | 78.6 |
| PubMedQA | not given | not given | 78.6 | 73.0 |

This is the most relevant evidence found, but the grounding and PDF sets are internal to Google and contain clinical records, not trials.

**Licence point.** The Health AI Developer Foundations terms are not open source. They define "Clinical Use" and pass conditions on to
anyone the model is distributed to. DALIL would not ship the weights, because the user downloads them, but the terms need reading by the
owner before MedGemma is offered in Settings.

### Independent evidence

- A 2026 preprint on extraction from medical documents found the best open model close to a commercial one (F1 76.2 against 79.2). It
  tested older models [3].
- A 2026 preprint on pathology reports found Qwen 3.5 27B and Gemma 4 31B clearly better than Gemma 3 27B and gpt-oss 20B [4].
- No independent comparison on randomized trials with the models recommended here was found.

These four points were read from search summaries, not from the full papers.

## B. Vision models

Every recommended Gemma and Qwen model already reads images, so a **separate vision model is not needed**, and it would compete for memory.

| Model | Licence | Size | Use |
| --- | --- | --- | --- |
| Gemma 4 26B / 12B (already loaded) | Apache-2.0 | none extra | Describe a figure, point to where a value may be |
| `qwen3-vl:8b` (in the brief) | Apache-2.0 | 6.2 GB | Superseded by Qwen 3.5, which includes vision |
| Granite Docling V2 2B | Apache-2.0 | 5.4 GB at 16 bits, MLX version exists | Page image to structure with positions. Test on tables that the parsers miss |
| PaddleOCR-VL 1.8 | Apache-2.0 | 1.9 GB, GGUF exists | Difficult scans |
| Surya OCR 2.5 | OpenRAIL | 1.4 GB | Licence limits commercial use |

**Never take numbers from a forest plot or graph with a vision model as extracted data.** Such a value has no text to check against. Offer it
only as a hint that a person has to read from the picture. Forest plots usually repeat their numbers as text, which the parser can read.

## C. Embedding models

| Model | Licence | Size | Dimensions | Note |
| --- | --- | --- | --- | --- |
| **`embeddinggemma-2:270m`** | Apache-2.0 | 0.3 GB | 768, can be cut to 256 | First choice to test: small, over 100 languages, 8K text |
| `embeddinggemma-biomed` | HAI-DEF terms | 1.3 GB in Ollama | 768 | On Google's card: PubMed questions 88.0 against 79.3, guidelines 47.4 against 31.0 (recall@1) |
| SPECTER3 base | Apache-2.0, research use guidelines | 1.2 GB | see card | Trained for scientific search. English. No Ollama version found |
| `qwen3-embedding:0.6b` | Apache-2.0 | 0.6 GB | 1024 | Solid, multilingual |
| `bge-m3` (in the brief) | MIT | 1.2 GB | 1024 | Still usable, no longer the obvious choice |
| `nomic-embed-text-v2-moe` | Apache-2.0 | 1.0 GB | 768 | No reason found to prefer it |
| Jina v5.1 | CC BY-NC | - | - | Rejected: non-commercial |

## D. Rerankers

| Model | Licence | Size | Note |
| --- | --- | --- | --- |
| MedCPT Cross-Encoder | other (NCBI) | 0.4 GB | Trained on PubMed searches. Measured here |
| Qwen3-Reranker-0.6B | Apache-2.0 | 1.2 GB | Multilingual |
| Nemotron 3.5 Rerank 1B | OpenMDW 1.1 | 3.1 GB | Also reads page images. Its card documents vLLM and Transformers |
| bge-reranker-v2-m3 | Apache-2.0 | 2.3 GB | Older |

One reranker was measured and showed no gain: `LOCAL_RAG_ARCHITECTURE.md`.

## Sources

1. https://lilting.ch/en/articles/qwen4-35b-a3b-evo-x2-m1max-test
2. https://developers.google.com/health-ai-developer-foundations/medgemma/model-card
3. https://www.medrxiv.org/content/medrxiv/early/2026/10/26/2026.01.19.26344287.full.pdf
4. https://www.medrxiv.org/content/medrxiv/early/2026/10/08/2026.10.07.26364402.source.xml

Model cards: `huggingface.co/<name>` for google/gemma-4-26B-A4B-it, google/gemma-4-12B-it, Qwen/Qwen3.8-27B, Qwen/Qwen4-35B-A3B,
ibm-granite/granite-4.2-8b, google/embeddinggemma-2, allenai/specter3-base, nvidia/Nemotron-3.5-Rerank-1B-BF16.

# Model Deployment Recommendation

These are **candidates for the test on the Mac**, not proven choices. No language model was run in this study. Memory figures add file sizes
and calculated context (32k tokens) to an estimated 1-2 GB of working memory. They leave out macOS and other programs (6-8 GB).

## A. Lightweight: 16-24 GB

| | |
| --- | --- |
| Language and images | `gemma4:12b-it-qat`, Q4_0 QAT, 7.15 GB. With 16 GB: `gemma4:e4b-it-qat`, 6.15 GB |
| Search | `embeddinggemma-2:270m`, 0.30 GB, with SQLite FTS5 |
| PDF | Existing readers, plus XML when available |
| Runtime | Ollama, already in DALIL |
| Peak memory for AI | About 10 GB |
| Good for | Screening, extraction from text, simple tables |
| Limits | Slower than the 26B (at most 14 tokens/s on an M3). Weaker knowledge scores |
| Install | `ollama pull gemma4:12b-it-qat` |
| Effort in DALIL | Small: a new entry in the model list |

## B. Balanced: 32 GB. Recommended

| | |
| --- | --- |
| Language and images | **`gemma4:26b-a4b-it-qat`**, Q4_0 QAT, 15.63 GB |
| Search | `embeddinggemma-2:270m`, 0.30 GB, with SQLite FTS5 and vectors in SQLite |
| Reranker | None at first |
| PDF | XML first, existing readers, Docling as background second reader for tables |
| Runtime | Ollama |
| Peak memory for AI | About 19 GB. Docling (2-3 GB) runs at another time |
| Good for | Everything in A, longer papers, harder tables, faster writing |
| Limits | Little room for other heavy programs. One request at a time |
| Install | `ollama pull gemma4:26b-a4b-it-qat` |
| Effort in DALIL | Model: small. Docling: medium. XML and search: large |

**On a Mac with 24 GB, use A.** One tester reported 2 tokens/s for this model with 24 GB.

## C. Advanced: 36 GB or more

| | |
| --- | --- |
| Language and images | `medgemma2:26b`, Q4_K_M, 18.74 GB, or `qwen3.8:27b`, Q4_K_M, 17.74 GB |
| Search | `embeddinggemma-biomed:740m`, 1.29 GB |
| Reranker | Qwen3-Reranker-0.6B, 1.2 GB, if the test shows a gain |
| PDF | As B, and Granite Docling V2 2B (5.4 GB) for tables that nothing else reads |
| Runtime | Ollama. The last two parts would need Python with PyTorch or MLX |
| Peak memory for AI | About 22-26 GB |
| Limits | MedGemma has its own licence terms. Qwen 27B is dense: at most 6 tokens/s on an M3 |
| Effort in DALIL | Large |

On 32 GB, the language models of C may run alone with other programs closed. Use them in the benchmark, not every day.

## Exact files

Read from the Ollama registry on 2026-12-23. A name can point to another file later, so compare the first digits of the ID in `ollama list`.

| Name | Manifest | Size |
| --- | --- | --- |
| `gemma4:26b-a4b-it-qat` | `2dd70431afed` | 15.63 GB |
| `gemma4:12b-it-qat` | `38044be4f923` | 7.15 GB |
| `gemma4:e4b-it-qat` | `ee6656371218` | 6.15 GB |
| `medgemma2:26b` | `7c9577954411` | 18.74 GB |
| `qwen3.8:27b` | `aaee06c39dcf` | 17.74 GB |
| `qwen3.5:9b` | `56671c2ab938` | 6.55 GB |
| `embeddinggemma-2:270m` | `c21dd30c1e38` | 0.30 GB |
| `embeddinggemma-biomed:740m` | `20fbc9799a5a` | 1.29 GB |

## Runtimes

| Runtime | For DALIL |
| --- | --- |
| **Ollama** | **Keep.** Already built in, checked by checksum, Mac and Windows, enforces the answer format, images and embeddings |
| llama.cpp server | Reserve. Same model files, finer control, but DALIL would have to manage it |
| MLX, MLX-LM | Mac only, so a second path for Windows. Useful for tests |
| LM Studio | For trying models by hand. Closed source, and users would have to install it |
| Transformers with PyTorch | Only inside Docling |
| vLLM | For servers |

## Settings to start with

`OLLAMA_NO_CLOUD=1`, `OLLAMA_MAX_LOADED_MODELS=2` (language and embedding), `OLLAMA_NUM_PARALLEL=1`, temperature 0, context up to 65,536 as now.
Do not reduce the precision of the context memory (`OLLAMA_KV_CACHE_TYPE`) without testing: these models need little of it.

# Apple Silicon Compatibility Audit

## 1. The target computer needs checking first

**Apple's specification pages list no M3 with 32 GB.**

| Chip | Memory options | Memory speed |
| --- | --- | --- |
| M3 | 8, 16, 24 GB | 100 GB/s |
| M3 Pro | 18, 36 GB | 150 GB/s |
| M3 Max | 36 GB and more | 300-400 GB/s |
| M4 | 16, 24, 32 GB | 120 GB/s |
| M1 Pro / M1 Max | 16, 32 GB / 32, 64 GB | 200 / 400 GB/s |

Sources: support.apple.com/en-us/118551, 118552, 117735, 117736, 121552, 111901.

Look at **Apple menu > About This Mac**. It matters: with 24 GB the 26B model is not comfortable and the 12B becomes the recommendation.

## 2. Memory budget for 32 GB

| Part | GB | Basis |
| --- | --- | --- |
| macOS, browser, other programs | 6-8 | Estimate |
| DALIL reading PDFs | 0.7 | Measured on Linux, with PyMuPDF loaded too |
| `gemma4:26b-a4b-it-qat`, weights | 15.6 | File size |
| Its context at 32k tokens | 1.0 | Calculated |
| Working memory of the runtime | 1-2 | Estimate |
| Embedding model | 0.3-0.6 | File size |
| Search index, 400,000 passages | see `LOCAL_RAG_ARCHITECTURE.md` | Measured |
| **Total while answering** | **about 25-28** | |
| Docling, if used | 2.0 | Measured on Linux. Run it before the AI, not beside it |

Rules that follow:

- **One language model in memory at a time.** Two of them do not fit.
- **One request at a time** with the 26B until measured. Each parallel request needs its own context memory.
- macOS lets the graphics chip use only a part of the memory, commonly reported as about two thirds on computers of this size. That is about
  21 GB here. The 26B QAT model fits; `medgemma2:26b` (18.7 GB) and `qwen3.8:27b` (17.7 GB) are close to the limit.

## 3. Speed

Nothing was measured on a Mac. Writing speed is limited by memory speed divided by the bytes read for each token. This gives a **ceiling**.

| Model | Bytes per token | M3 / M4 / M3 Pro ceiling | Measured by others |
| --- | --- | --- | --- |
| Gemma 4 26B MoE | about 2.2 GB (share of active experts) | 46 / 55 / 69 tokens/s | 64 on an M3 Max [1]; 16-22 on an M4 Pro with 24 GB [2] |
| Gemma 4 12B | 7.0 GB | 14 / 17 / 21 | not found |
| Qwen 3.8 27B | 16.8 GB | 6 / 7 / 9 | 16.5-17.3 for similar dense models on an M3 Max [1] |

**The 26B should write faster than the 12B**, although it is larger, because it uses only 3.8B parameters for each token. A dense 27B will be
about 7 times slower than the 26B by this calculation.

Reading the paper is a second cost: about 10,000-20,000 tokens before the first answer. DALIL already avoids paying it twice (since 1.7.1).

## 4. Formats

| Format | Where it runs | Assessment for DALIL |
| --- | --- | --- |
| **GGUF, QAT Q4_0** | Ollama, llama.cpp, all systems | **Recommended.** The model was trained for this precision, and one file serves Mac, Windows and Linux |
| GGUF Q4_K_M | same | Default when no QAT version exists |
| GGUF Q5_K_M, Q6_K, Q8_0 | same | Better for 12B and smaller if a test shows a gain. Too large for 26B |
| MLX NVFP4 | Ollama on Mac | Same size class. Ollama reports about half the quality loss of Q4_K_M for the 12B |
| MLX 4, 5, 6, 8 bit | MLX-LM, LM Studio | Good on a Mac, but no Windows |
| MLX 16 bit | MLX | Too large |

A GGUF file does not run in MLX. They are separate downloads.

**An important detail for JSON.** Ollama's MLX engine used to ignore the required answer format without any warning
(ollama issue 16563). This was fixed on 2026-08-26 (pull request 17929). DALIL pins 0.40.25 of 2026-12-19, so it should contain the fix, but
this was not confirmed by running it. The fix supports only a part of JSON Schema. **Test DALIL's schemas before offering any `-mlx` model.**

## 5. The brief's starting choices

| Proposed | Verdict |
| --- | --- |
| Qwen3-8B Q5_K_M | No. Its context needs 4.5 GiB at 32k tokens, four times as much as Gemma 4 26B, and its limit of 40K tokens is below DALIL's 65,536 |
| Qwen3-VL-8B Q4_K_M | No. A second model is not needed |
| BGE-M3 | Acceptable, but test smaller and biomedical models first |

## Sources

1. https://hiesch.eu/blog/llamacpp-benchmarks-speculative-decoding/ (M3 Max, 64 GB, May 2026)
2. Search summary of an unnamed benchmark; treat as weak evidence. Another report there gives 2 tokens/s with 24 GB, which suggests swapping.

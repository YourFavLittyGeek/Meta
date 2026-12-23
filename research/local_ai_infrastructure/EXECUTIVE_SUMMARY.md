# Executive Summary: Local AI for DALIL

2026-12-23. Describes v1.8.0. Step 1 below has been done since: `IMPLEMENTED_FIXES.md`.

## Recommendation

**Keep DALIL's design and Ollama. On a 32 GB Mac, test `gemma4:26b-a4b-it-qat` (15.6 GB) as the new local model. Improve the reading of tables
before anything else.**

DALIL already has most of what the brief asks for: exchangeable AI providers, exact quotes, program checks, a second reading, human
confirmation and offline scan reading. Missing are structured documents, search in full texts and reliable tables.

## Main findings

1. **Tables are a weak point that can be measured.** In 19 trials, DALIL's reader got 62% of the numeric table cells right and Docling 86%
   (difference 24 points, 95% interval 9 to 44). The AI also receives the page text, where 97% of the rows are intact. The effect on
   final values is therefore smaller and not yet known.
2. **The brief's models are outdated.** Qwen3-8B needs four times as much context memory as Gemma 4 26B. Qwen3-VL is not needed, because Gemma 4
   reads images.
3. **A small hole in the checks.** The shared check accepts "79" with a quote that says "97". The review screen warns about it, but the stored
   result does not.
4. **"100% private" cannot be claimed yet.** Reading, scan recognition and search worked without a network on Linux. No complete test with a
   model was done, and Ollama's cloud features are not switched off.
5. **Check the Mac.** Apple lists no M3 with 32 GB. With 24 GB, use `gemma4:12b-it-qat` instead.

## Not done

- **No language model was run.** Every statement about answer quality comes from the makers or other people.
- Nothing was measured on a Mac.
- Vision models, Docling inside the packaged app, and Darkline (installation blocked) were not tested.

## Answers to the 12 questions

| # | Question | Answer |
| --- | --- | --- |
| 1 | Main reasoning model? | `gemma4:26b-a4b-it-qat` for 32 GB, `gemma4:12b-it-qat` for less. To be confirmed by the benchmark |
| 2 | Figures and tables? | The same model, only as a hint. Numbers come from XML, the PDF readers and Docling |
| 3 | Best embedding model? | Start with `embeddinggemma-2:270m`. Compare with the biomedical version on your own questions |
| 4 | Is a reranker necessary? | **No.** It showed no gain in our test (-0.013, 95% interval -0.052 to 0.023; 60 questions, one reranker) and took 5 s per question |
| 5 | Main PDF reader? | XML first when available, otherwise the present reader. Docling as second reader for tables |
| 6 | Ollama, MLX or llama.cpp? | Ollama |
| 7 | LM Studio only for development? | Yes |
| 8 | Best local vector database? | SQLite: FTS5 for words, vectors in the same file. Qdrant, Chroma and FAISS are not needed at this size |
| 9 | Can everything work offline? | Yes by design, after the downloads. Collecting papers needs internet. Not yet proven end to end |
| 10 | Main limits of 32 GB? | One language model at a time, one request at a time, Docling not beside the model, no 35B models |
| 11 | What first? | Number-in-quote check, the two table faults, cloud features off, model ID saved. Then the benchmark |
| 12 | What stays independent of the provider? | Prompts, schemas, evidence, checks, confirmations, search index, exports, benchmark |

## Next steps, each needs approval

| Step | Content | Size |
| --- | --- | --- |
| 1 | Small fixes from question 11. **Done** | Small |
| 2 | Benchmark on your Mac: 30 papers, values extracted by two people, 48 GB of model downloads | The human extraction is most of the work |
| 3 | New model choices in Settings, from the result | Small |
| 4 | Finish P2: XML first, renumber its database change | Large |
| 5 | Docling as second table reader, if step 2 shows a gain in final values | Medium |
| 6 | Search in full texts | Medium |

Details: `MODEL_DEPLOYMENT_RECOMMENDATION.md` (three configurations), `DECISION_RECORD.md`, `BENCHMARK_AND_VALIDATION_PLAN.md`.

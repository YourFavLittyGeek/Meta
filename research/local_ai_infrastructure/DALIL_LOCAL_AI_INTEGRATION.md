# DALIL Local AI Integration

A design only. Nothing in the application was changed.

## 1. What exists

| Need from the brief | In v1.8.0 | Action |
| --- | --- | --- |
| Interface that hides the AI provider | `ScreeningBackend.generate_json(prompt, schema)`, with Gemini and Ollama behind it (`pipeline/screener.py`) | **Reuse.** Do not add a framework such as LangChain |
| Structured answers | Pydantic schema sent as Ollama `format`, checked again afterwards | Reuse |
| Local model setup | `web/local_ai.py` installs Ollama with a checksum | Reuse, new model list after testing |
| Different models for screening and extraction | Two settings exist, but the app sets both to the same model | Keep one local model: two do not fit |
| Second reading and number checks | `pipeline/checks.py` | Reuse |
| Human confirmation and history | Append-only tables | Leave as they are |
| Background jobs | `Job` threads in `web/autopilot.py` | Reuse for Docling and indexing |
| Images to the model | Missing | Small addition to `OllamaBackend` |
| Embeddings and search in full texts | Missing | New, separate module |
| Structured documents | Only on the P2 branch | Finish P2 |

## 2. Flow

```
PDF or XML -> readers -> document with positions -> search index
                                 |                      |
                                 v                      v
                        parts for the question  <-  hybrid search
                                 |
                                 v
                    generate_json (Ollama | Gemini)
                                 |
                                 v
        program checks: quote, page, number in quote, second reader
                                 |
                                 v
                     person confirms -> stored history
```

## 3. Choosing the model

Not a "smart" router. A fixed table that a person can read and that is saved with each result:

| Task | Local model |
| --- | --- |
| Screening, extraction, bias suggestions, questions | The one chosen language model |
| Difficult figure or table | The same model with the page image |
| Search | Embedding model |
| Numbers, statistics, quotes, positions | **No model.** Program code |

DALIL must never switch from a local model to Gemini by itself, for example after an error. That would send text out.

## 4. New pieces, smallest first

1. `OLLAMA_NO_CLOUD=1` when DALIL starts Ollama. Save the model digest in `extraction_runs.model_version` (the column exists and is empty).
2. Number-in-quote check inside `validate_extracted_cell`.
3. The two table faults.
4. Bigger model choices in `local_ai.py`, by memory. Only after the benchmark.
5. P2 documents. **Its database change is number 2, and so is the `libraries` change in v1.8.0.** It must become number 3, and the merge has a
   conflict in `core/migrations.py`. Backup must also include `sources/`.
6. Docling as a background second reader. It is large: PyTorch and its models. Offer it as an extra download, like Ollama.
7. Search in full texts (`LOCAL_RAG_ARCHITECTURE.md`).

## 5. Independent of any provider

Prompts and schemas, evidence records, validation, confirmations, the search index format (with the name and digest of the embedding model),
exports and the benchmark. Then a model can be replaced without touching the reviews.

If a second engine is ever needed, one class that speaks the OpenAI-style API covers llama.cpp, LM Studio, MLX-LM and vLLM. Do not build it now.

# Local RAG Architecture

DALIL has no search inside full texts today. The star map compares words of titles and abstracts (`web/starmap.py`) and is separate.

## 1. Is it needed?

**Not for extraction from one paper.** A trial fits into the model's context, and DALIL already picks the best pages and tables for a second,
closer look. Search is useful for questions across many papers, such as "Which trials reported major bleeding?". It comes after the evidence layer.

## 2. Measured: search methods

NFCorpus: 3,633 medical abstracts, 323 real questions with known answers. Higher is better. 256 tokens per text.

| Method | nDCG@10 | Found in the first 100 |
| --- | --- | --- |
| Words only (SQLite FTS5, BM25) | 0.328 | 24.9% |
| Meaning, BGE-small (general, 384 numbers) | 0.344 | 29.9% |
| Meaning, MedCPT (biomedical, 768 numbers) | 0.369 | 34.2% |
| Words + BGE-small | 0.368 | 31.0% |
| Words + MedCPT | 0.374 | 34.4% |
| **Words + both** | **0.381** | 34.3% |

| Comparison, nDCG@10 | Difference | 95% interval |
| --- | --- | --- |
| Words + both, against words only | **+0.053** | 0.039 to 0.069 |
| Words + both, against MedCPT alone | +0.012 | -0.004 to 0.028 |
| **Reranking the first 20 (60 questions)** | **-0.013** | -0.052 to 0.023 |

- **Combining words and meaning is better than words alone.** That it beats a biomedical model alone was not shown.
- **The reranker showed no gain.** It took 5.3 s per question on this processor. The test was small and used one reranker, so a small gain
  is not excluded.

**Limits.** These are abstracts on nutrition in English, not passages of trials. The recommended EmbeddingGemma models, BGE-M3 and the Qwen
reranker were **not** measured. The first choice rests on their makers' scores, size and licence.

## 3. Measured: a large library

| 400,000 passages, about 4,000-8,000 papers (estimate) | Result |
| --- | --- |
| Build the word index | 13.6 s, 0.44 GB |
| Word search | 49 ms (slowest 71 ms) |
| Compare all vectors, 256 numbers each | 20 ms, 0.41 GB |
| Compare all vectors, 768 numbers each | 57 ms, 1.23 GB |

Random vectors and repeated texts on Linux, held in memory. **Comparing everything is fast enough. A vector database is not needed.**

## 4. Choice of storage

| Option | Assessment |
| --- | --- |
| **SQLite: FTS5 and vectors as BLOB, compared with NumPy** | **Recommended.** No new dependency, one file |
| sqlite-vec | Same place, less memory. Young (0.1.9), no Windows ARM version, and must be tested in the packaged Mac app |
| FAISS | Fast, but only an index. Not needed below millions of passages |
| Qdrant | Good server, but a second program to install and back up |
| Chroma | Adds many packages for no gain here |

Keep the index in its **own file**, not in the review database. It can be rebuilt at any time and needs no change of the production database.

## 5. Design

**Passages.** One passage per paragraph, 150-400 words, never across sections. A whole table is one passage, with its caption and headings
repeated if it has to be split. A figure is its caption. Leave out the reference list, but keep the citations in the text.

**Stored with each passage.** Report ID, file checksum, section, page, position, kind, exact original text, embedding model with digest, and
the version of the passage rules.

**Search.**

1. Filter by project and included papers. Text of one project must never appear in another.
2. 100 results by words and 100 by meaning, combined by rank (RRF, k = 60).
3. At most 3 passages from one paper, about 12 in total. Add the neighbours of each.
4. The model answers with passage numbers and quotes. Program code checks each quote.
5. If nothing fits: "Not found in these papers". Search misses things, so an answer **never proves that something was not reported**.

A question such as "In how many trials ...?" must be counted from confirmed values in the database, not from search results.

**Changing the embedding model** means building a new index. Vectors of two models cannot be mixed.

## 6. Order

Words only first (no model at all), then vectors when the test with 50 own questions shows a gain, then a reranker only with a proven gain.

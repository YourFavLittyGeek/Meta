# Decision Record

**Date:** 2026-12-23. **Status:** proposed, waiting for the owner's approval. **Scope:** research only.

**Start:** commit `61ac16d9fb96f9ecbb20aadf1d92c3e034a143ce` (main, v1.8.0). **Branch:** `claude/modest-fermi-xqxo47`.
**Changes:** only new files in `research/local_ai_infrastructure/`. No application code, database, interface or dependency was changed during the research. Approved fixes made later: `IMPLEMENTED_FIXES.md`.

| # | Decision | Reason | Confidence | What would change it |
| --- | --- | --- | --- | --- |
| 1 | Test `gemma4:26b-a4b-it-qat` first on 32 GB, `gemma4:12b-it-qat` on less | Fits, fast for its quality, reads images, Apache-2.0 | Medium | The benchmark on the Mac |
| 2 | No change of the default model before the benchmark | Published scores do not show extraction quality | High | - |
| 3 | Keep Ollama | Works, checked, all systems | High | A proven fault with the needed schemas |
| 4 | LM Studio only for trying models | Closed source, extra program | High | - |
| 5 | XML first when the paper has it | No guessing. 20 of 20 read in P0.1 | High | Different versions of XML and PDF |
| 6 | Keep the PDF readers, add Docling as second table reader | +24 points in cells (95% interval 9-44) | Medium | No gain in final values, or packaging fails |
| 7 | No PyMuPDF, Marker or MinerU | Licences. PyMuPDF also showed no clear gain | High | - |
| 8 | SQLite for the search index | One file, one backup, fast enough | High | Millions of passages |
| 9 | No reranker at first | See the measurement in `LOCAL_RAG_ARCHITECTURE.md` | Medium | A gain on the user's own questions |
| 10 | No separate vision model, no numbers from graphs | Memory, and nothing to check them against | High | - |
| 11 | Finish P2 rather than write a new document layer | Tested code exists | Medium | Its open review points cannot be solved |

## Open points

1. **Which memory?** The owner has an M3 Pro and an M4 Pro. Apple lists neither with 32 GB.
2. The P2 branch and v1.8.0 both use database version 2. P2 must be renumbered.
3. The brief names `research/manuscript_neurology_stage1/` and `research/dalil-p1-architecture`. Neither is on GitHub, so they were not reviewed.
4. MedGemma's licence terms need the owner's reading.
5. Darkline was not tested, because its installation was blocked.

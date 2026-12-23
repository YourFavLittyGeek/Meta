# DALIL P2 — Known Limitations and Deferred Work

## Known Limitations
1. **Pre-existing `pytest` suite not run here:** `pytest`, `httpx`, `pypdf`, and `pdfplumber` are not installed globally in this container. Full regression must be run in DALIL's configured virtualenv before release/merge.
2. **HTML ingestion deferred:** No production publisher HTML parser is included in P2; `resolve_anchor()` supports HTML byte-offset verification once an HTML parser lands.
3. **No live wall-clock parser timeout wrapper yet:** XML parsing uses byte caps (`15 MB`), full-buffer `<!ENTITY>` rejection, and streaming depth abort (`MAX_DEPTH = 128`), but not a cross-platform subprocess/signal timeout yet.
4. **No UI changes in P2:** Document lifecycle status enums (`DocumentStatus`) are implemented in `models.py` and persisted in `canonical_documents`, ready for future UI surfacing without redesigning the current UI.
5. **Reversible migration note:** SQLite v2 migration is strictly additive and non-destructive; SQLite `DROP COLUMN` / downgrade migration is deferred (standard backup-first restore via `backup_database()` applies).

## Explicitly Deferred Scope
Multi-publisher HTML extraction, universal OCR expansion, figure interpretation, automatic statistical outcome extraction, automated RoB judgements, automatic meta-analysis generation, custom model training, automatic learning from user corrections, external AI document processing, and distributed ingestion.

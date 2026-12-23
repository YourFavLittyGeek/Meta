# Scientific PDF Intelligence Architecture

## 1. What DALIL already has (v1.8.0)

| Part | State | Decision |
| --- | --- | --- |
| pypdf page text with page anchors (`pipeline/pdf_parser.py`) | Working | Keep. It anchors the quotes |
| Table reader from word positions (`pipeline/tables.py`) | Working, weak on some layouts | Keep. Fix two faults (section 3) |
| Scan reading, Apple Vision or RapidOCR (`pipeline/ocr.py`) | Working | Keep. Also save line positions and confidence |
| Docling parser class | Written, optional, not in the packaged app | Use for tables, after a packaging test |
| GROBID parser class | Placeholder that raises an error | Leave |
| JATS XML parser and evidence anchors (branch `implementation/document-intelligence-p2`) | Working in isolation, own review says NO-GO | Best base for structured evidence. Finish it, do not rewrite |
| Sections, paragraphs, positions, figure captions | Missing in main | Take from JATS and Docling |

## 2. Measured: reading tables

19 open-access (CC BY) randomized trials from 19 journals, 61 tables, 794 rows, 2,879 numeric cells. The publisher's XML is the reference.
Values in brackets are 95% bootstrap intervals over papers.

| Reader | Numeric cells correct | Whole row correct | Row label not found | Seconds per paper |
| --- | --- | --- | --- | --- |
| **Docling 2.159.2** | **86.2%** (70-98) | **87.3%** (75-95) | 3.0% | 42 |
| PyMuPDF 2.3, lines | 69.0% (42-90) | 75.9% (56-90) | 7.3% | 5.7 |
| PyMuPDF 2.3, text | 64.5% (39-85) | 64.6% (46-78) | 8.8% | 6.2 |
| DALIL 1.8.0 | 62.0% (42-82) | 64.2% (44-81) | 17.3% | 0.9 |

- **Docling minus DALIL: +24.2 points (95% interval 9.3 to 43.8).** Docling was better in 11 papers, equal in 7 and worse in 1.
- DALIL against PyMuPDF: no clear difference. PyMuPDF is also AGPL or paid, so it is not an option for a closed-source DALIL.
- **97.4% of the rows are intact in DALIL's plain page text.** The AI gets this text as well as the tables, so a badly read table does not
  always lead to a wrong value. How often it does was not measured.
- Together, DALIL's reader and Docling contain 91.6% of the rows (727 of 794). Docling alone: 87.3%.

**Limits.** The scoring ignores whether a number sits under the right **column heading**, which matters for treatment against control. Only
CC BY trials were used, with no scans. Times are from a shared Linux computer with two threads. A few papers dominate: one has 603 of the
cells. Docling still missed 241 of 447 cells in PMC6442116 and 68 of 93 in PMC5106623, so its output needs checking too.

## 3. Two faults in DALIL's own table reader

Seen in the output, worth fixing whatever else is decided:

1. **`72 ± 8` becomes `72 8`** when the ± has a slightly different height. It lands in a separate row (34 such rows in PMC6872511).
2. **The first number sticks to the row label** when the gap is narrow (PMC10027732: 21 of 106 cells correct).

It also found no table at all in three papers (PMC12699659, PMC5106623, PMC6862531).

## 4. Which reader for what

| Source | Reader | Reason |
| --- | --- | --- |
| Open-access paper with XML in Europe PMC | **JATS XML first** | No guessing: the publisher's own rows, columns and signs. In P0.1, 20 of 20 files were read |
| Normal PDF, text and quotes | Existing pypdf | Page text is what the quote check uses |
| Tables in a PDF | Existing reader first; **Docling as second reader** in the background | Far better, but 47 times slower here |
| Scanned page | Apple Vision or RapidOCR | Already works offline |
| Table that both readers disagree on | Show the page to the person. Optionally a vision model as a hint | A model must not decide between them |
| Figures and forest plots | Show the figure with its caption | Numbers only if they are text in the PDF |

Always check that the XML and the PDF are the same version of the article (DOI and title) before linking them.

### Other tools

| Tool | Assessment |
| --- | --- |
| Marker | Weights under OpenRAIL-M with a revenue limit. Not chosen |
| MinerU | Extra licence conditions. Not chosen |
| GROBID | Apache-2.0. Good for headings and references with positions, but needs Java and does not support Windows |
| PaddleOCR, Tesseract | Only if Apple Vision and RapidOCR prove too weak |
| Darkline | Not tested. Installing it was blocked in this environment |

## 5. Evidence that can be checked

### Current state

DALIL accepts an AI value only with an exact quote that is on the stated page. Human confirmations are never overwritten.

**A gap, tested here** (`benchmark/value_in_quote.py`): for the sentence "97 of 410 adults", `validate_extracted_cell` marks **79** as valid
with a verified quote. The web screen does catch it and shows "79 does not appear in the quote" (`web/server.py:255`). So the reviewer is
warned, but the stored result and any other code that uses the pipeline are not. Move this check into the shared validator.

### Target record

Every value keeps: report ID, SHA-256 of the file, reader and version, page, section, table and cell or figure number, position on the page,
exact quote, raw text, normalized value, status, model digest, and who confirmed it. P2's `EvidenceAnchor` already has most of these.

### Rules

1. **Program code finds the quote and its position.** The model only suggests a quote. It never supplies a page or coordinate that is trusted.
2. The number must be in the quote or in the cell.
3. If two readers give different values for one cell, show both and mark it "Check". Never choose silently.
4. A value from a picture is marked "Read from picture" and cannot be confirmed in bulk.
5. Missing stays missing. The states are: found, not reported, unreadable, conflicting.
6. Changing the reader never changes a confirmed value. The new reading is stored beside it.

Checks 1 and 2 prove that a value **is in the paper**, not that it is the **right** value (right group, time point and outcome). Only a person
or a tested second reading can judge that.

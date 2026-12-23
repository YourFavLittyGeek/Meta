# Benchmark and Validation Plan

## 1. Measured, calculated, not known

| Topic | Status |
| --- | --- |
| Table reading, 4 readers, 19 trials | Measured |
| Search methods, one public medical test set | Measured, see `LOCAL_RAG_ARCHITECTURE.md` |
| Reading and scan recognition without network, on Linux | Measured |
| Context memory, speed ceilings | Calculated |
| **Accuracy of any language model on DALIL's tasks** | **Not known** |
| **Speed and memory on the target Mac** | **Not known** |
| Vision model on tables or figures | Not known |

## 2. The deciding test: models on real extraction

**Papers.** 30 trials: 10 with simple tables, 10 with difficult tables, 5 scanned, 5 with results only in the text. The 19 trials in
`results/manifest.json` can be the start. **None of them may be used to adjust prompts.** Use other papers for that.

**Reference values.** Two people extract the same 15 fields each, without seeing AI output, and settle differences together. That gives 450
values. This is the most work and cannot be done by a model.

**Fields.** Randomized per group, events and total per group for one outcome, hazard ratio with interval, mean and SD, age, follow-up, and
at least 3 fields that some papers do **not** report.

**Models.** `gemma4:26b-a4b-it-qat`, `gemma4:12b-it-qat`, `medgemma2:26b`, `qwen3.5:9b` as the present baseline. Same prompt, temperature 0,
same Ollama version. Download: 48 GB in total. Test one, then delete it, if space is short. Repeat 5 papers three times to see whether answers vary.

**Measures.**

| Measure | Definition | Needed to become the default |
| --- | --- | --- |
| Correct values | Equal to the reference after normalizing | At least 5 points better than `qwen3.5:9b`, and the interval of the difference excludes 0 |
| **Wrong with a valid quote** | Wrong value that passes every program check | At most 2%, and not above the baseline |
| Invented | A value where the paper reports none | At most 2% |
| Missed | "Not reported" although it is there | Reported, no limit |
| Broken answers | JSON that cannot be used | At most 1% |
| Time per paper | From start to last value | At most 10 minutes on the target Mac |
| Peak memory and swapping | Activity Monitor or `memory_pressure` | No red memory pressure |

Compare models on the same papers and calculate intervals **by paper**, not by value. With 450 values, 2% means 9 mistakes, so the
estimate stays rough (about 1-4%). If two models are close, choose the smaller.

"Wrong with a valid quote" matters most. The reviewer sees a green check, and the error can reach the meta-analysis.

## 3. Other tests

| Test | How | Pass |
| --- | --- | --- |
| Table readers with column headings | Extend `score.py`: number, row and column | Docling at least 10 points better than DALIL |
| Does a better table help? | Same model with DALIL's tables, Docling's and the XML's | More correct values. **If not, do not add Docling** |
| Docling in the packaged app | Size, start time and speed on Mac and Windows | Under 1 minute per paper on the Mac |
| Search in full texts | 50 questions with known passages from the user's papers | Right passage in the first 10 for at least 90% |
| Arabic questions | 20 of the 50 in Arabic | Within 10 points of English |
| Screening | Existing reviews with known decisions | Sensitivity at least 95%, lower limit reported |
| Offline | `PRIVACY_AND_SECURITY_AUDIT.md`, section 5 | No outside connection |
| Upgrade | Copy of an old database | Everything confirmed is unchanged |

The limits in both tables are proposals. Agree on them before the first run, not after.

## 4. Repeat the measurements

```
python3 benchmark/fetch.py corpus                       # downloads the papers, writes manifest.json
python  benchmark/tables_light.py /path/to/Meta corpus light.json   # DALIL and PyMuPDF
python  benchmark/tables_docling.py corpus docling.json 0 1
python  benchmark/score.py corpus score.json light.json docling.json | python benchmark/paired.py
python  benchmark/agree.py corpus agree.json light.json docling.json
sh      benchmark/runret.sh                             # search methods and scale
```

The papers are not in the repository. `results/manifest.json` has their PMC numbers and SHA-256 checksums.

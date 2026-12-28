# Privacy and Security Audit

## 1. Four different claims

| Claim | What it means | DALIL with a local model |
| --- | --- | --- |
| Open-weight model | The model file can be downloaded | Yes |
| Open-source software | The program's code can be read | Ollama yes. DALIL itself is "all rights reserved" |
| Works offline | The task finishes without internet | Partly shown here, see section 4 |
| Verified zero network | Nothing even tries to connect | **Not shown yet.** Needs the Mac test in section 5 |

A local model alone does not make DALIL "100% private". Do not claim that.

## 2. What DALIL 1.8.0 does today

| Area | Finding | Where |
| --- | --- | --- |
| Address of the app | Only `127.0.0.1`, with a host check and an origin check on requests that change data | `web/server.py:535-540, 660, 680` |
| Address of Ollama | Started on `127.0.0.1` | `web/local_ai.py:202` |
| Consent | Gemini and any Ollama on another computer need explicit consent | `core/config.py:138-164` |
| Browser content | Content policy allows only the app itself | `web/server.py:74` |
| Download of Ollama | Fixed version and SHA-256 | `web/local_ai.py:34-38` |
| Download of models | By name. Ollama checks the files against their manifest, but **the name can point to another model later** | `web/local_ai.py` |
| Logs | Keys and passwords are removed | `core/logging_utils.py` |
| Scans | Read on the computer | `pipeline/ocr.py` |

## 3. Gaps

| # | Gap | Risk | Proposal |
| --- | --- | --- | --- |
| 1 | **No strict offline switch.** Searches, free PDFs, OpenAlex citations and the network check are separate features | Medium | One setting that refuses every connection except to this computer |
| 2 | **Ollama's cloud features are not switched off.** DALIL does not set `OLLAMA_NO_CLOUD` | Low to medium: a cloud model has to be chosen first | Set `OLLAMA_NO_CLOUD=1` where DALIL starts Ollama. An Ollama that the user started keeps its own setting |
| 3 | A cloud model behind the local Ollama address would count as local, because consent looks only at the address | Medium | Refuse model names with a cloud tag, or ask Ollama where the model runs |
| 4 | The exact model is not recorded. `extraction_runs.model_version` exists but nothing fills it | Reproducibility | Save the digest from `/api/tags` |
| 5 | The database, PDFs, scan text and a future search index are not encrypted by DALIL | Lost computer | Tell users to turn on FileVault or BitLocker. Own encryption is not worth its complexity now |
| 6 | With MLX models, Ollama can keep conversation state on disk, for 24 hours by default | Text of papers stays on disk | Set `OLLAMA_KV_CACHE_DISK_SIZE=0` if MLX models are offered |
| 7 | Text inside a PDF can try to instruct the AI | Wrong suggestions | Already limited: a quote must be in the paper and a person confirms. Keep it so, and give the reading model no tools |

Gap 3 was found by reading the code. It was not tried with a real cloud model.

## 4. What was tested here

DALIL 1.8.0 ran on Linux in a network namespace without any connection (`benchmark/offline.py`):

| Step | Result |
| --- | --- |
| Connection to the internet | Refused, as intended |
| Read a 3-page trial PDF with its tables | Worked, 2 tables |
| Read a page as a picture (RapidOCR) | Worked, 4,348 characters in 11.7 s |
| Build and search a full-text index | Worked |
| Ask an AI model | **Not tested.** No model was downloaded |

This shows that reading and scan recognition need no downloads at run time. It does not show that nothing tries to connect.

## 5. Offline acceptance test for the Mac

1. Install DALIL, download the model, and process one paper. Quit both programs.
2. Turn Wi-Fi off, unplug the network and restart the computer.
3. Add a new PDF, one of them scanned. Read, index, search, ask, and confirm a value. Every step must finish.
4. Repeat **with the network on** while recording connections of DALIL and Ollama:
   `sudo lsof -i -n -P | grep -iE 'dalil|ollama|python'` every second, and a firewall such as LuLu that asks for each connection.
5. Pass: no connection other than `127.0.0.1` in offline mode. Any other address is a failure, even if the task worked.

Step 4 matters most. Step 3 alone only proves that the programs tolerate missing internet.

## 6. Supply chain

- Prefer models from Ollama's own library or the maker's Hugging Face page, not copies by strangers.
- GGUF and safetensors hold data, not programs. Do not load `.bin` or pickle files, and never use `trust_remote_code`.
- Docling fetches its models from Hugging Face at first use. If it is adopted, package them with a checksum, as is done for Ollama.
- LM Studio is closed source, so its behaviour cannot be checked in code.

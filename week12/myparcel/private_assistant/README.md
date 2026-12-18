# Private Business Assistant — MyParcel

> **SYNTHETIC TRAINING DATA — NOT A REAL COMPANY.** Contracts, carriers, rates, invoices,
> ledger entries and correspondence in `fixtures/` are fictional. Never place real
> business documents in this demo directory.

A local-only assistant for the founder's laptop. It answers questions about the synthetic
contracts, purchasing ledger, invoices and inbox, cites the file and section/row it used,
and computes every financial total in Python. Ollama may rephrase the supplied facts; it
may not invent a number.

The assistant does **not** send email, pay invoices, mutate the ledger, write to the source
directory or upload documents to a cloud service. It reads files read-only.

## What it answers

| Question | Deterministic source |
| --- | --- |
| Total expenses, revenue and net result | `financial-data/ledger.csv` rows, summed with `Decimal` |
| Paid, open and total invoices | `financial-data/invoices.csv` |
| Why paid invoices differ from ledger expenses | Ledger + invoice rows + payment notice PN-001 |
| What is still unpaid | Open invoice INV-2026-007 + reminder PN-002 |
| Payment period, liability, cancellation, rates, effective date | Contract and policy sections |
| Which carrier exceeds the €43/m³ policy cap | Policy cap compared with binding contract rates |
| Cheapest binding rate / highest liability | Deterministic comparison of extracted terms |
| Other questions | Keyword retrieval over local files, with file and locator citations |

A question with no matching local material returns "I could not find an answer..." and does
not call the model. A model draft that contains a number absent from the retrieved facts is
discarded and the deterministic answer is shown instead.

## Run it

Use Python **3.11+**. Commands below are PowerShell from the project root.

```powershell
cd private_assistant
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# Return to the project root so `-m private_assistant` can find the package.
cd ..
.\private_assistant\.venv\Scripts\python.exe -m private_assistant status
.\private_assistant\.venv\Scripts\python.exe -m private_assistant ask "What are our total expenses and net result?"
```

Run the web UI (also from the project root):

```powershell
.\private_assistant\.venv\Scripts\python.exe -m private_assistant serve
# http://127.0.0.1:8765
```

The UI has no authentication and is reachable by any local process or user that can reach
loopback. Stop it after the demo. It never binds to a LAN interface: a non-loopback
`PRIVATE_ASSISTANT_HOST` is rejected at startup.

### Hybrid retrieval (capstone extension)

Retrieval now combines the deterministic keyword scorer with **local semantic
embeddings** and fuses both rankings with Reciprocal Rank Fusion (RRF, k=60):

- `embeddings.py` — `SentenceTransformerEmbedder` runs a local `sentence-transformers`
  model (default `paraphrase-multilingual-MiniLM-L12-v2`, which handles the Dutch
  emails and English questions). The model runs on this machine only; the first real
  run downloads its weights from Hugging Face once, after which it works offline.
- `vector_index.py` — persistent Chroma collection in `PRIVATE_INDEX_DIR`
  (default `.cache/private_assistant/chroma`, gitignored). The index directory must stay
  **outside** `PRIVATE_DATA_DIR`; fixture files stay read-only. Passage ids are content
  hashes, so only new or edited passages are re-embedded and stale vectors are removed.
- `retrieval.py` — `hybrid_search()` merges keyword hits and vector hits with RRF and
  drops vector matches whose cosine distance exceeds `PRIVATE_VECTOR_MAX_DISTANCE`
  (default `0.75`). If the embedding model or Chroma is unavailable, for example when
  `PRIVATE_VECTOR_ENABLED=false` or dependencies are not installed, the function falls
  back to the exact previous keyword-only `search()` behaviour.

Financial totals, contract-term extraction, citations and numeric grounding are
unchanged; hybrid retrieval only feeds the generic-question path and the excerpt
selection for the local model.

Evaluate keyword vs hybrid retrieval on the local question set:

```powershell
.\private_assistant\.venv\Scripts\python.exe -m private_assistant.eval.rag_eval --compare
.\private_assistant\.venv\Scripts\python.exe -m private_assistant.eval.rag_eval --compare --json
```

The question set lives in `private_assistant/eval/questions.json` (20 positive
questions with expected `source#locator` keys and 5 negative questions) and reports
hit@3, MRR and the share of negative questions that return nothing.

### Tests and lint

```powershell
cd private_assistant
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m ruff check .
```

The checked-in `pyproject.toml` puts the project root on `sys.path` for tests, so run
`pytest` from inside `private_assistant/` (or pass `private_assistant/tests` explicitly from
the root). The package itself is imported from the project root.

## Ollama

The assistant talks only to a local Ollama daemon over its HTTP API. No Ollama Python SDK,
cloud client or embedding service is imported.

1. Install Ollama for Windows from <https://ollama.com/download>.
2. Start it (the installer usually runs it in the background): `ollama serve`.
3. Pull a model. The default configuration expects `llama3.1:8b`:
   ```powershell
   ollama pull llama3.1:8b
   ollama list
   ```
4. Verify the API without sending any document:
   ```powershell
   Invoke-RestMethod http://127.0.0.1:11434/api/tags
   ```
5. Ask a question normally, or check the configured model:
   ```powershell
   .\private_assistant\.venv\Scripts\python.exe -m private_assistant status
   ```

A smaller or larger local model can be configured with `OLLAMA_MODEL`. Quality varies;
the deterministic totals and citations are the control, not the model. A model that is not
installed produces a clear "run: ollama pull ..." message and the deterministic fallback.

The development machine had Ollama running but **not** the default `llama3.1:8b`. Real
inference was verified with the already-installed `qwen2.5:3b-instruct-q4_K_M`:

```powershell
$env:OLLAMA_MODEL = "qwen2.5:3b-instruct-q4_K_M"
.\private_assistant\.venv\Scripts\python.exe -m private_assistant ask `
  "What are our total expenses and net result?"
```

That returned `Mode: local-model` with €10,640.00 expenses, €11,660.00 revenue and
€1,020.00 net, plus ledger row citations. Use whichever model is installed locally; pull
`llama3.1:8b` only if you want the default.

### If Ollama is unavailable during a demo

This is a supported path, not a hidden bypass:

```powershell
.\private_assistant\.venv\Scripts\python.exe -m private_assistant ask `
  "What are Van Dijk's payment and liability terms?" --no-llm
```

- `--no-llm` skips the model entirely and prints the deterministic answer.
- With `PRIVATE_FALLBACK=true` (the default), a missing daemon, missing model or model error
  automatically produces the same deterministic answer, labelled `Mode: fallback` with a
  notice. Every figure still comes from Python.
- With `PRIVATE_FALLBACK=false`, the CLI exits with an error instead of falling back.

`--json` prints the answer, mode, notice and source list as structured JSON for scripts.

## Configuration

Copy `.env.example` to `.env` at the project root if you need to override defaults. The
assistant also honours variables already in the environment.

| Variable | Default | Meaning |
| --- | --- | --- |
| `PRIVATE_DATA_DIR` | `fixtures` | Read-only data root. Relative paths resolve from the project root. |
| `OLLAMA_BASE_URL` | `http://127.0.0.1:11434` | Must be loopback; remote URLs are rejected. |
| `OLLAMA_MODEL` | `llama3.1:8b` | Any model already pulled into local Ollama. |
| `PRIVATE_ASSISTANT_HOST` | `127.0.0.1` | Must be loopback. `0.0.0.0` and LAN addresses are rejected. |
| `PRIVATE_ASSISTANT_PORT` | `8765` | Web UI port on loopback. |
| `PRIVATE_FALLBACK` | `true` | Use the labelled deterministic answer when the model is unavailable. |
| `PRIVATE_VECTOR_ENABLED` | `true` | Use hybrid keyword + embedding retrieval; `false` forces keyword-only. |
| `PRIVATE_EMBED_MODEL` | `paraphrase-multilingual-MiniLM-L12-v2` | Local sentence-transformers model name or path. |
| `PRIVATE_INDEX_DIR` | `.cache/private_assistant/chroma` | Chroma cache directory. Must be outside `PRIVATE_DATA_DIR`. Relative paths resolve from the project root. |
| `PRIVATE_VECTOR_MAX_DISTANCE` | `0.75` | Maximum cosine distance for a vector match to be kept (0–2). |

The Ollama base URL is validated before any request. Credentials, query strings and remote
hosts are rejected so a configuration mistake cannot silently ship documents to a cloud
endpoint.

## Data boundary and file handling

- Allowed file types: `.md`, `.txt`, `.csv`, `.json`, `.xlsx`.
- Hidden paths and symlinks are skipped. Every resolved path must stay under
  `PRIVATE_DATA_DIR`; traversal and absolute paths outside the root are rejected.
- Per-file and file-count limits are applied before reading. Unreadable files are skipped;
  their contents are not logged.
- The source fixtures are opened read-only. The assistant never writes to them. The
  vector index cache lives outside the data directory (`PRIVATE_INDEX_DIR`); putting it
  inside `PRIVATE_DATA_DIR` is rejected at startup.
- Embeddings are computed by a local model on this machine. Its weights are downloaded
  from Hugging Face once on first use; no document text is uploaded during that or any
  later request.
- The HTTP server logs **method, path and status only**. It does not log the question,
  answer, document text or arbitrary headers.
- The browser UI has no external scripts, fonts, images or analytics. Its Content Security
  Policy allows only same-origin requests and inline styles/scripts.
- The only outbound HTTP request in the package is to the configured loopback Ollama URL.

### What "local" does and does not guarantee

Local inference alone does **not** guarantee privacy. Backups, OS telemetry, crash dumps,
terminal scrollback, screen sharing, malware, physical access and cloud-synced folders
(OneDrive, Dropbox, iCloud Drive) can still expose the files. Do not point
`PRIVATE_DATA_DIR` at a cloud-synced folder for real data. Do not expose port 11434 or 8765
to the LAN or internet. Ollama itself is a separate local service with its own logs and
model downloads; review its configuration before using real material.

The answers are not legal, tax or financial advice. A local model can still be wrong; the
citations and Python-computed figures are the auditable controls.

## How an answer is produced

```
question
   │
   ├─ path/type validation ──► allowlisted local files (read-only)
   ├─ deterministic financial parser (Decimal) ──► totals + row citations
   ├─ deterministic contract parser ──► terms + section citations
   ├─ keyword + local-embedding retrieval (RRF fusion) ──► relevant passages for explanation
   │     └─ fallback: keyword-only search if embeddings/Chroma are unavailable
   │
   └─ if Ollama is available:
          facts + selected excerpts ──► local model draft
          numeric grounding check ──► accept, or discard and use fallback
```

The model receives only the deterministic facts and a small number of retrieved excerpts,
not the whole data directory. The grounding check compares every number in the draft with
the numbers present in those inputs. A draft that fails is not shown.

The parsers are intentionally tuned to the fixture wording. They are not a general
contract-AI product; a new supplier document format may need parser changes and tests.

## Tests and verification

Checks run from `private_assistant/`:

```powershell
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m pytest
```

Results:

- **39 tests passed**.
- Ruff reported **All checks passed**.
- Tests cover path traversal, symlink/hidden/large-file skipping, loopback and remote-URL
  rejection, fixture citation locators, `Decimal` totals, all four contract extracts,
  rate-cap and cheapest-rate comparisons, labelled fallback, ungrounded-number rejection,
  disabled fallback, no-model mode and the loopback HTTP UI (health, HTML and `POST
  /api/ask`). The suite also includes socket-refusal tests for the deterministic and
  local-model paths, an assertion that prompts carry only retrieved material, and a check
  that the request log never contains the question text.
- **Verified on this machine:** Ollama was reachable on loopback and a real local answer
  with `qwen2.5:3b-instruct-q4_K_M` returned grounded totals and citations (`Mode:
  local-model`). The default `llama3.1:8b` was not installed.
- **Not verified:** manual interaction with the browser UI in a real browser, and any
  other model's output quality. The UI's HTTP behavior is covered by the test above; the
  browser layout has not been visually checked.
- **Hybrid retrieval (capstone extension):** 55 tests passed and Ruff passed with fake
  embedder/Chroma doubles (incremental indexing, stale-vector removal, distance filter,
  RRF fusion, keyword fallback). A real smoke run with the already-cached
  `all-MiniLM-L6-v2` model on the 25-question eval set moved hit@3 from 0.65 (keyword)
  to 0.70 (hybrid) and MRR from 0.4917 to 0.6167, with negative clean rate 0.80 at
  max distance 0.75. The default multilingual model
  `paraphrase-multilingual-MiniLM-L12-v2` was not downloaded during the session and its
  scores are unverified; it should improve the Dutch-email questions.

## Known limitations

- Answers are in English. Dutch source material is quoted but not translated by the
  deterministic path.
- Retrieval is hybrid (keyword + local dense embeddings). Paraphrases are better
  covered than before, but vector ranking depends on the chosen local model and the
  distance threshold; if the model or Chroma is unavailable the assistant degrades to
  keyword-only search. There is no learned re-ranker.
- Single-turn only: no conversation history, follow-up resolution or document upload.
- The contract parser recognises the four fixture documents. It extracts rates, payment
  periods, cancellation terms, liability limits and effective dates; it is not a general
  legal-document parser.
- Financial rules cover the supplied ledger and invoice CSVs. They do not model tax,
  accrual accounting, partial payments, credits or multi-currency entries. A non-EUR row
  is rejected rather than converted.
- `openpyxl` is required for `.xlsx`; without it, spreadsheets are skipped.
- No OCR for scans/PDFs, no email client integration, no write access.
- The local UI has no authentication. Loopback is the boundary, and any local user can
  reach it.
- A model can still produce a plausible but wrong explanation; numeric grounding prevents
  invented figures, not every interpretive error.

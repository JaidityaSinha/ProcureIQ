
<img width="1920" height="1080" alt="Screenshot 2026-12-05 235528" src="https://github.com/user-attachments/assets/cce10426-fba7-439e-b217-ad65d6ee1c1a" />


# ProcureIQ

ProcureIQ is a construction procurement specialist for extracting vendor quotations, checking their evidence and arithmetic, comparing bids, and reviewing technical compliance and commercial risk. It is designed to expose specialist capabilities to an Amber-style orchestrator through MCP tools. [Kaya’s challenge description](https://kaya-ai-grand-challenge.devpost.com/) describes Amber as coordinating procurement work and handing jobs to specialist agents; its public page does not specify an integration endpoint or authentication contract, so this project provides the specialist interface rather than a live Kaya connection.

## Local setup (Windows PowerShell)

Prerequisites: Python 3.11 or newer, Node.js 20 or newer, npm, and a Groq API key for PDF extraction. Comparison and analysis tests do not call Groq.

```powershell
cd C:\Users\jaidi\Documents\ProcureIQ\backend
py -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r app\requirements.txt
if (!(Test-Path .env)) { Copy-Item .env.example .env }
# Edit backend\.env and set GROQ_API_KEY
python -m uvicorn main:app --reload --port 8000
```

In a second terminal:

```powershell
cd C:\Users\jaidi\Documents\ProcureIQ\frontend
npm install
npm run dev
```

Open `http://localhost:5173`. The React development server forwards API requests to `http://127.0.0.1:8000`. FastAPI docs are at `http://127.0.0.1:8000/docs`.

When built, the frontend is also served by FastAPI at `http://127.0.0.1:8000`:

```powershell
cd C:\Users\jaidi\Documents\ProcureIQ\frontend
npm run build
```

Local metadata and extracted quotation JSON are stored in `backend/data/procureiq.sqlite3` by default. Set `PROCUREIQ_DB_PATH` to use a different SQLite file. To use PostgreSQL, set `DATABASE_URL=postgresql+psycopg://user:password@localhost:5432/procureiq`; this takes precedence over SQLite and the schema is initialized at API startup. Original PDF bytes are not retained. New `.env` files, SQLite files, node modules, and frontend build output are ignored by Git. If `backend/.env` is already tracked in your checkout, remove it from version control before committing.

## Automated checks

From the backend directory:

```powershell
.venv\Scripts\python.exe -m pytest tests -q
.venv\Scripts\python.exe -m compileall -q main.py app tests
```

From the frontend directory:

```powershell
npm run build
```

The tests cover bid matching and price arithmetic, Indian currency parsing, evidence retention, compliance outcomes, risk rules, SQLite persistence, and the comparison API. No test makes a Groq call.

## Manual demo

1. Start the API and frontend using the commands above.
2. Upload at least two quotation PDFs from the app. The extraction endpoint checks the PDF, extracts text, calls Groq, validates extracted evidence and financial calculations, and saves the resulting quotation. PDFs need selectable text; scanned PDFs currently need OCR before upload.
3. Select the saved quotations in **Vendor bids**. Open a row to inspect extracted fields, evidence/financial validation state, line items, and cited evidence.
4. Choose **Compare bids**. Review matched and uncertain item groups, unit and line-total differences, financial totals, commercial terms, and evidence.
5. Keep the default technical requirements or edit the JSON in **Technical requirements**, then run the compliance review. Findings include compliant, non-compliant, and unclear outcomes with evidence when present.
6. Run **Commercial risk review** to see rule-based flags for advance payment, delivery duration, warranty periods, exclusions, missing commercial fields, and financial validation errors.

You can run tests without a Groq key. Upload and extraction require `GROQ_API_KEY` in `backend/.env`.

## API outline

- `POST /api/v1/quotations/extract` — upload/extract and persist a quotation.
- `GET /api/v1/quotations` and `GET /api/v1/quotations/{document_id}` — list and retrieve saved quotation records.
- `POST /api/v1/quotations/compare` — compare either `{ "document_ids": ["...", "..."] }` or `{ "quotations": [ ... ] }`.
- `GET /api/v1/comparisons` and `GET /api/v1/comparisons/{comparison_id}` — list and retrieve saved comparisons.
- `POST /api/v1/quotations/compliance` — accepts document IDs and structured requirements.
- `POST /api/v1/quotations/risks` — accepts document IDs and optional risk thresholds.
- `GET /api/v1/analyses` and `GET /api/v1/analyses/{analysis_id}` — retrieve saved compliance and risk results.

The API is intended for a trusted local demo and does not yet implement user authentication or multi-tenant authorization. Keep it on localhost until those are added.

## MCP / Amber-style handoff

Start the local stdio MCP server from the backend directory:

```powershell
.venv\Scripts\python.exe -m app.mcp_server
```

It exposes four tools: `list_extracted_quotations`, `compare_vendor_quotations`, `check_technical_compliance`, and `flag_procurement_risks`. Configure an MCP host to launch that command with `backend` as its working directory and the same `PROCUREIQ_DB_PATH` used by FastAPI. The handoff is read/analysis-only; it does not place orders, email vendors, or call an Amber service. Connect a live Kaya Amber environment only after Kaya provides the supported tool protocol, authentication, and registration process.

## Important limits

- Item matching uses deterministic description similarity and conservative technical conflict checks. `possible_match` and `unmatched` results need human review.
- Compliance and risk results are deterministic checks on extracted text. They are screening findings, not approval or procurement recommendations.
- The current SQLite repository is suitable for a local demo. A deployed multi-user product needs PostgreSQL, migrations, authentication, authorization, backups, and operational monitoring.
- Amber is exposed through MCP tools locally; actual Kaya platform registration/connection remains subject to their integration contract.

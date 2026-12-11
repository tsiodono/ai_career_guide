# AI Career Guide

AI Career Guide is a local career-planning demo built for a CS 301R final project. It helps a user look past job titles, compare the responsibilities in several postings with their interests, identify résumé-supported skills and learning needs, and turn confirmed learning needs into a draft study roadmap. An optional scheduling flow can propose study sessions and, after the user approves the exact proposal, create events in Google Calendar.

The app is designed around a simple idea: the user decides which work they want, while the model helps interpret varied job-posting language. A recommendation is not treated as confirmed until the user reviews it.

## What the app does

1. **Direction:** Start a session, add up to five job postings, and answer up to six clarification questions over one or more turns. The career analyst compares responsibilities, qualifications, and the user's answers, then returns a responsibility-focused summary for review and confirmation. Job titles provide context; they do not determine the recommendation.
2. **Skills:** Add résumé text or upload a text-based PDF. The app compares the résumé with the confirmed direction, shows evidence excerpts, and lets the user correct uncertain assessments. Missing résumé evidence is treated as “not enough evidence,” not proof that a skill is absent. The app can also search for relevant field skills and show up to three findings that pass a separate source and relevance review.
3. **Plan:** Set a start date, target completion date, weekly study-hour limit, and time zone. The planner creates a draft roadmap with weekly tasks, estimated hours, and deliverables based on confirmed learning needs. The user can download a complete draft as a PDF.
4. **Calendar (optional):** Enter available days and time windows, request a schedule proposal, and inspect it. The user can edit or reject the proposal, or approve that exact proposal version. Only after approval does the backend call Google Calendar MCP to create events.

## Architecture

```mermaid
flowchart LR
  User[User] <--> UI[React + TypeScript web app<br/>Direction · Skills · Plan]
  UI <--> API[FastAPI REST API<br/>session state · versions · validation]
  API <--> Flow[Python workflow coordinator]
  Flow --> Career[Career analyst<br/>postings + interests]
  Career --> Gap[Gap analyst<br/>résumé evidence + skill research]
  Gap --> Planner[Planner<br/>confirmed learning needs → roadmap]
  Planner --> Scheduler[Scheduler<br/>roadmap + availability → proposal]
  Flow <--> OpenAI[OpenAI Responses API<br/>structured outputs]
  Gap -. optional web search .-> Search[OpenAI web search]
  API --> Files[PDF handling<br/>résumé text extraction · roadmap export]
  User -. approves exact proposal .-> API
  API -. approved create_event only .-> Calendar[Google Calendar MCP]
```

The React and TypeScript frontend is served locally by Vite. It sends requests to the FastAPI backend through `/api`, which Vite proxies to `http://127.0.0.1:8000` during development. The backend coordinates the workflow, calls model roles in sequence, validates their structured results, and returns versioned state to the browser.

The four primary model roles—career analyst, gap analyst, planner, and scheduler—use separate prompts and Pydantic schemas with the OpenAI Responses API. The Skills stage may add a web-search request and a separate review call before it includes external skill findings. The backend, not the model, chooses and calls the Google Calendar MCP `create_event` tool after user approval; the model does not select Calendar tools through function calling.

## Design and safeguards

- **Structured output:** Each primary role returns a typed result with named fields and allowed states. This gives later workflow stages a predictable contract. A valid schema does not prove that the interpretation is correct, so evidence checks and user review are still part of the workflow.
- **Evidence checks:** Career requirements must cite submitted job postings. Résumé evidence IDs must match the current résumé, and quoted excerpts must match extracted source text. Users can correct skill assessments before planning.
- **Deterministic validation:** Backend code enforces posting and upload limits, input versions, planning dates and weekly hours, schedule availability, session lengths, event overlap, and proposal approval. Changing upstream inputs invalidates dependent results so old analyses are not silently reused.
- **Human checkpoints:** The user confirms the career summary, reviews and corrects skill assessments, reviews the roadmap, and approves or rejects the exact schedule proposal before any Calendar event is created.
- **Model usage reporting:** The backend records model-reported calls and token usage by workflow stage and estimates cost using its bundled price table. Estimates are not available for every model and do not include separate web-search tool fees.

## Technology

- **Frontend:** React, TypeScript, Vite, and Vitest.
- **Backend:** Python, FastAPI, Pydantic, and the OpenAI Python SDK.
- **Document handling:** `pypdf` extracts text from résumé PDFs; ReportLab renders roadmap PDFs.
- **Calendar:** Google OAuth and Google Calendar MCP, with the refresh token stored through the operating system keyring (Windows Credential Manager on the documented Windows setup).
- **State:** In-memory Python dictionaries with workflow versions. There is no database or persistent application session store.

## Requirements

- Python with support for the packages in `backend/app/requirements.txt`.
- Node.js 22.12 or later and npm.
- An OpenAI API key and a model that supports structured outputs.
- Google OAuth client credentials only if using the Calendar connection.

## Run locally

### 1. Configure and start the backend

From the repository root in PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\app\requirements.txt
```

Create a private `.env` file in the repository root:

```dotenv
OPENAI_API_KEY=your-openai-api-key
OPENAI_MODEL=your-structured-output-model

# Needed only for Google Calendar:
GOOGLE_CALENDAR_MCP_CLIENT_ID=your-google-oauth-client-id
GOOGLE_CALENDAR_MCP_CLIENT_SECRET=your-google-oauth-client-secret
# Optional; defaults to the primary calendar. Use a Google Calendar ID.
GOOGLE_CALENDAR_ID=your-calendar-id
# Optional; this is the default callback URL:
GOOGLE_CALENDAR_MCP_REDIRECT_URI=http://127.0.0.1:8000/calendar/oauth/callback
```

Keep `.env` private; it is listed in `.gitignore`. The Google OAuth client must allow the configured redirect URI. Calendar setup is not required to use the Direction, Skills, or Plan workflow.

Start the backend:

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --reload
```

The API listens at `http://127.0.0.1:8000`. Check `http://127.0.0.1:8000/health`; interactive OpenAPI documentation is at `http://127.0.0.1:8000/docs`.

### 2. Start the frontend

In a second terminal, from the repository root:

```powershell
cd frontend
npm ci
npm run dev
```

Open `http://127.0.0.1:5173`. Vite proxies `/api` requests to the backend at port 8000. If the backend uses another port, update the proxy in `frontend/vite.config.ts`.

### 3. Use the workflow

Create a session and add postings in Direction. Review and confirm the resulting career summary before moving to Skills. Add résumé text or a supported PDF, run the gap analysis, and save any needed skill corrections. In Plan, enter planning constraints and generate a roadmap. Calendar is optional: connect Google, enter availability, request a proposal, and review it before approving or rejecting it.

For Calendar setup, open `http://127.0.0.1:8000/calendar/oauth/start` and complete Google's consent flow. Then use `GET /calendar/mcp/tools` or the app's connection check to confirm that the backend can discover available MCP tools. This connection check lists tools; it does not create events.

## API overview

All `/sessions/current/...` routes require an `X-Session-ID` header. Create a session with `POST /sessions` and use the returned ID for subsequent requests.

| Area | Routes |
| --- | --- |
| Health and session | `GET /health`; `POST /sessions`; `GET /sessions/current`; `DELETE /sessions/current` |
| Job postings | `POST /sessions/current/job-postings` |
| Career direction | `GET` and `POST /sessions/current/career-analysis`; `POST /sessions/current/career-analysis/confirm` |
| Résumé and skills | `PUT /sessions/current/resume`; `PUT /sessions/current/resume/pdf`; `GET` and `POST /sessions/current/gap-analysis`; `PUT /sessions/current/gap-analysis/corrections` |
| Planning and roadmap | `PUT /sessions/current/planning-constraints`; `GET` and `POST /sessions/current/roadmap`; `GET /sessions/current/roadmap/export/pdf` |
| Calendar schedule | `GET /sessions/current/schedule`; `POST /sessions/current/schedule/proposal`; `PUT /sessions/current/schedule/approval`; `POST /sessions/current/schedule/commit` |
| Calendar connection | `GET /calendar/oauth/start`; `GET /calendar/oauth/callback`; `GET /calendar/mcp/tools` |

For exact request and response contracts, use `/docs` while the backend is running or see `backend/app/schemas.py`.

## Inputs and document handling

- Up to **five** job postings and **50,000 total normalized characters** across their text.
- Résumé text up to **50,000 characters**.
- Résumé PDF up to **5 MiB** and **25 pages**. The backend extracts text and does not retain the uploaded PDF. Password-protected and scanned PDFs that require OCR are unsupported; paste résumé text or use a text-based PDF.
- Roadmap PDF export formats the saved, complete draft on the backend. It does not make another model call and is not retained as an application file on the server.

## Data and privacy notes

- The backend sends the inputs needed for analysis to the configured OpenAI Responses API. The OpenAI requests set `store=False`; account-level provider data controls and policies still apply.
- The optional field-skill research call sends confirmed role families, responsibilities, and interest themes to OpenAI web search. Résumé text is not part of that web-search request.
- The frontend stores only the session ID in `sessionStorage`. Posting drafts, clarification answers, résumé text, and files are held in browser memory; refreshing can discard unsent inputs.
- Session and workflow data exist in backend process memory and are cleared when the session is deleted or the backend restarts. Run one backend worker; multiple workers would not share session state.
- Google OAuth refresh credentials are stored through the operating system keyring, not in the project `.env` file.

## Current limitations

- The app is a local, single-user demo. It has no user accounts, database, or durable session storage.
- Calendar proposals use the availability the user enters. The app does **not** read existing Calendar events or check free/busy conflicts, so it cannot prevent conflicts. Events go to the primary calendar by default unless a Calendar ID is configured; attendees are not added.
- Calendar event creation is not automatically retried. If the connection fails after a commit request, the outcome may be unknown; check Google Calendar before trying again to avoid duplicates.
- The roadmap is a draft, not a promise that a career goal will be achieved. The app does not track task completion, provide a roadmap-review endpoint, or automatically revise a roadmap. Update supported dates or hours and regenerate when needed.
- There are no individual posting edit/delete routes. Input changes invalidate downstream results, which must be regenerated from the latest confirmed versions.
- Model output can be incomplete or wrong even when it passes schema checks. Review recommendations, citations, evidence, and schedules before relying on them.

## Development and checks

Frontend scripts, run from `frontend/`:

```powershell
npm run check
npm test
npm run build
```

Backend offline tests, run from the repository root after installing the backend requirements:

```powershell
.\.venv\Scripts\python.exe -m pip install -r backend\app\requirements.txt
.\.venv\Scripts\python.exe -m unittest discover -s backend\tests -v
```

The offline backend tests use mocked model responses and synthetic inputs; they do not make live model requests or create Calendar events. A manual end-to-end run is needed to validate local credentials, OAuth, and live Calendar behavior.

Development-only synthetic previews are available from the Vite server and do not call the API:

- `http://127.0.0.1:5173/?preview=direction`
- `http://127.0.0.1:5173/?preview=skills`
- `http://127.0.0.1:5173/?preview=plan`
- `http://127.0.0.1:5173/?preview=infeasible`

## Repository layout

```text
backend/
  app/
    agents/       Role-specific model calls and result validation
    prompts/      Instructions for model roles and research review
    main.py       FastAPI routes and session workflow
    schemas.py    Pydantic API and model-result contracts
    *_pdf.py      Résumé extraction and roadmap PDF rendering
    usage.py      Token usage and estimated-cost reporting
    google_calendar_mcp.py  OAuth and Calendar MCP calls
  tests/          Offline backend tests with mocked model responses
frontend/
  src/            React stages, API client, workflow logic, and previews
  README.md       Frontend details and known UI/API behavior
REPORT_WORKSHEET.md  Notes used to prepare the final project report
```

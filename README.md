# AI Career Guide

AI Career Guide is a local career-planning demo. It combines a FastAPI backend with a React, TypeScript, and Vite frontend. The workflow takes job postings through career clarification, résumé evidence review, a weekly learning roadmap, and an optional Google Calendar schedule proposal.

The frontend is in frontend/; the API is in backend/app/. OpenAPI documentation is available at /docs while the backend is running. This README describes the current checkout; see frontend/README.md for frontend behavior and known UI/API limits.

## Requirements

- Python with support for the backend dependencies.
- Node.js 22.12 or later and npm.
- An OpenAI API key and a model that supports structured outputs.
- Google OAuth client credentials only if using the Calendar connection.

## Configure the backend

From the repository root, create and install the Python environment:

~~~powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\app\requirements.txt
~~~

Create or update a private .env file in the repository root with:

~~~dotenv
OPENAI_API_KEY=your-openai-api-key
OPENAI_MODEL=your-structured-output-model
GOOGLE_CALENDAR_MCP_CLIENT_ID=your-google-oauth-client-id
GOOGLE_CALENDAR_MCP_CLIENT_SECRET=your-google-oauth-client-secret
# Optional; defaults to the primary calendar. Use a Google Calendar ID.
GOOGLE_CALENDAR_ID=your-calendar-id
# Optional; this is the default callback URL:
GOOGLE_CALENDAR_MCP_REDIRECT_URI=http://127.0.0.1:8000/calendar/oauth/callback
~~~

Keep credentials private and do not commit .env. The Google OAuth client must allow the configured redirect URI. Calendar authorization is stored in Windows Credential Manager through keyring; connecting Calendar is optional for the résumé and roadmap workflow.

Start the backend from the repository root:

~~~powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --reload
~~~

The API listens at http://127.0.0.1:8000. Use one worker because session state is held in process memory. The API health check is http://127.0.0.1:8000/health and interactive API docs are at http://127.0.0.1:8000/docs.

## Start the frontend

In a second terminal, from the repository root:

~~~powershell
cd frontend
npm ci
npm run dev
~~~

Open http://127.0.0.1:5173. Vite proxies /api requests to the backend at port 8000. Change the proxy in frontend/vite.config.ts if the backend uses another port.

Useful frontend checks:

~~~powershell
npm run check
npm test
npm run build
~~~

These commands run TypeScript checking, frontend tests, and a production build. Development-only synthetic previews are available by adding ?preview=direction, ?preview=skills, ?preview=plan, or ?preview=infeasible to the Vite URL; they do not call the API.

## Product workflow

1. **Direction:** create a session, add up to five job postings, answer any career clarification questions, and explicitly confirm the career summary.
2. **Skills:** paste résumé text or upload a text-based PDF, run gap analysis, inspect evidence excerpts, and answer requested skill confirmations. Missing résumé evidence does not establish that a skill is absent.
3. **Plan:** set start and target dates, weekly study hours, and time zone. Generate a weekly learning roadmap and download a PDF of a complete draft.
4. **Calendar:** optionally connect Google Calendar, provide availability, generate and inspect a schedule proposal, and explicitly approve or reject that exact proposal. Calendar events are sent only after approval.

The API uses versioned state. When an upstream input changes, dependent results are invalidated; use the latest versions returned by the API. See /docs and backend/app/schemas.py for exact request and response contracts.

## API capabilities

All /sessions/current/... routes require an X-Session-ID header. Create a session with POST /sessions.

| Area | Routes |
| --- | --- |
| Session | POST /sessions, GET /sessions/current, DELETE /sessions/current |
| Job postings | POST /sessions/current/job-postings |
| Career direction | GET and POST /sessions/current/career-analysis; POST /sessions/current/career-analysis/confirm |
| Résumé | PUT /sessions/current/resume; PUT /sessions/current/resume/pdf |
| Skill gap | GET and POST /sessions/current/gap-analysis; PUT /sessions/current/gap-analysis/corrections |
| Roadmap | PUT /sessions/current/planning-constraints; GET and POST /sessions/current/roadmap; GET /sessions/current/roadmap/export/pdf |
| Calendar schedule | GET /sessions/current/schedule; POST /sessions/current/schedule/proposal; PUT /sessions/current/schedule/approval; POST /sessions/current/schedule/commit |
| Calendar connection | GET /calendar/oauth/start, GET /calendar/oauth/callback, GET /calendar/mcp/tools |

Job postings are limited to five and 50,000 total normalized text characters. Résumé text is limited to 50,000 characters. PDF uploads are limited to 5 MiB and 25 pages; the backend extracts text but does not retain the uploaded PDF. Scanned PDFs that need OCR are not supported. The roadmap PDF route returns the current, complete draft and does not make a model call.

## Connect and use Google Calendar MCP

With the backend running and the Google OAuth values configured, open http://127.0.0.1:8000/calendar/oauth/start in a browser and complete Google's consent flow. The callback is /calendar/oauth/callback; after connecting, GET /calendar/mcp/tools checks the MCP connection and lists available tools without creating an event.

The app does not read existing Calendar events or check free/busy conflicts. It proposes sessions from the roadmap and availability that you enter. Proposals explicitly report that calendar conflicts were not checked. Review the dates and details before approving.

The schedule flow is:

1. Generate a current, reviewable roadmap and submit availability to POST /sessions/current/schedule/proposal.
2. Inspect the returned proposal and approve or reject that exact proposal_id and proposal_version with PUT /sessions/current/schedule/approval.
3. Only after approval, call POST /sessions/current/schedule/commit with that proposal ID to create events through Google's Calendar MCP server.
4. Read GET /sessions/current/schedule for the proposal, approval, execution status, and per-event results.

The demo creates events on the primary calendar without attendees. Event creation is not automatically retried. If a request has an unknown outcome, check Google Calendar before taking further action to avoid duplicates.

## State, model usage, and limitations

- Session and workflow data live in backend process memory and are cleared when the server restarts or the session is deleted. Use one backend worker.
- Successful model calls record token counts and an estimated cost for supported models. Usage totals are session-scoped and reset with the session or backend process. Estimates depend on the bundled price table and can be unavailable for unlisted models.
- The skills stage uses OpenAI web search with the confirmed role names, interests, and preferred responsibilities. A separate model call checks each cited finding for relevance, source support, and overlap with the job postings. Up to three reviewed recommendations appear with source links and go through the same résumé and user confirmation workflow. If search or review is unavailable, the app still compares the résumé with the job postings. Web search tool fees are separate from the token estimate.
- Career, gap, roadmap, and schedule proposal generation use model output validated against backend schemas. Validation does not guarantee that the interpretation or recommendations are correct; review the results.
- The roadmap is a learning draft, not a guarantee that a goal will be achieved. The app does not track task completion.
- Calendar scheduling is optional and requires Google OAuth setup. It creates events only after explicit approval; it does not inspect existing events or automatically reschedule conflicts.
- The app has no automated roadmap revision or roadmap review endpoint. Revise supported constraints and regenerate when needed.

## Offline backend tests

From the repository root, install backend development dependencies and run the suite:

~~~powershell
.\.venv\Scripts\python.exe -m pip install -r backend\requirements-dev.txt
.\.venv\Scripts\python.exe -m unittest discover -s backend\tests -v
~~~

The offline backend tests use mocked model responses and synthetic inputs; they do not make live model requests or create Calendar events. A manual end-to-end run is still needed to validate your local credentials and Google OAuth configuration.

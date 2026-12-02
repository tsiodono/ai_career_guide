# AI Career Guide

Local course demo under development. The current backend supports pasted job
postings, career clarification, and explicit confirmation of a career summary.
Gap analysis, the frontend, roadmap generation, export, and Calendar integration
are planned stages.

## Run the backend

Run these PowerShell commands from the repository root:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\app\requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Set `OPENAI_API_KEY` and `OPENAI_MODEL` in `.env`. Use a model that supports
structured outputs. Keep an existing `.env`; credentials remain on the backend.

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --reload
```

Open <http://127.0.0.1:8000/docs> for the interactive API. Use one server worker:
sessions live only in memory and disappear on reset or server restart. Automatic
session expiry is a later step. Model requests have a 30-second timeout with no
automatic retries and use `store=False`.

## Try career discovery

1. Call `POST /sessions` and copy the returned `session_id`.
2. Pass it as `X-Session-ID` on subsequent session requests. In the API docs,
   each operation has a field for this header.
3. Call `POST /sessions/current/job-postings` with
   `{"text": "Build Python APIs.\n\nDesign and test backend services."}`.
   Add up to five postings, with at most 50,000 total normalized text characters.
4. Call `POST /sessions/current/career-analysis` with
   `{"version": 0, "answers": []}`. This makes a real model call.
5. Read `analysis.status` in the response. For `needs_clarification`, submit
   answers using the returned version and question IDs:

   ```json
   {
     "version": 1,
     "answers": [
       {"question_id": "career-v1-q1", "answer": "I prefer building APIs."}
     ]
   }
   ```

6. Repeat until `analysis.status` is `ready_to_confirm`. Check the summary, then
   call `POST /sessions/current/career-analysis/confirm` with
   `{"version": 2}`, replacing `2` with the latest returned version.
7. `GET /sessions/current/career-analysis` returns the draft and confirmation.
   You can correct an earlier answer by sending its original question ID and
   new answer with the **current** version to the analysis endpoint.

Analysis responses contain `version`, `analysis`, `confirmed_summary`, and
`analysis_in_progress`; model output is nested under `analysis`. A model response
never grants confirmation. Adding a posting clears prior answers, analysis,
and confirmation. Re-running analysis or correcting an answer also clears the
previous confirmation. Versions increase after each successful analysis.

Stale requests return 409. Model failures return 502, and timeouts return 504;
saved answers remain available for a retry with the same version. Fetch the
current state after a conflict. An old result cannot be saved if inputs changed
or the session was reset while the model was running. Citation IDs and any
quoted text are checked against the submitted postings; this check does not
guarantee that the model's interpretation is correct.

## Run offline regression tests

```powershell
.\.venv\Scripts\python.exe -m pip install -r backend\requirements-dev.txt
.\.venv\Scripts\python.exe -m unittest discover -s backend\tests -v
```

Tests use synthetic postings, dummy configuration, and fake model responses.
They make no OpenAI or Calendar requests. Real model behavior still needs a
manual smoke test through the API before the course demonstration.
## Frontend workspace

The React/TypeScript notebook UI is in `frontend/`. Start the backend using the command above, then run these commands in another terminal from the repository root:

```powershell
cd frontend
npm ci
npm run dev
```

Open http://127.0.0.1:5173. The development server proxies API requests to the backend on port 8000. See `frontend/README.md` for checks, development previews, session behavior, deployment wiring and API limitations. The frontend uses the implemented routes; older feature descriptions in this README may not reflect the latest backend stage.


## Roadmap PDF template

Completed roadmap drafts can be downloaded from the Plan screen as PDFs. Install the updated backend requirements before starting Uvicorn. The fixed template is implemented in `backend/app/roadmap_pdf.py`; export uses saved session data and makes no model request. PDFs are labeled drafts. The export route requires the session header and current roadmap version.

## Model usage

Successful Responses API calls record model-reported input, cached-input,
output, and reasoning token counts by workflow stage. The app calculates an
estimated USD cost using the bundled class pricing table in
`backend/app/usage.py` and shows the session totals in the workspace footer.
Pricing is available only for models listed in that table; update the rates
when provider prices change. Usage totals stay in the in-memory session and
clear when the session is reset or the backend restarts. Prompts and uploaded
document text are not stored as part of usage tracking.

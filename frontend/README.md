# AI Career Guide frontend

A React and TypeScript workspace for the existing FastAPI career-discovery, résumé review, and roadmap endpoints.

## Run locally

Use Node.js 22.12 or later (verified with Node 24). From this directory:

```powershell
npm ci
npm run dev
```

Keep the backend running in another terminal, using your existing environment and configuration. From the repository root, for example:

```powershell
python -m uvicorn app.main:app --app-dir backend --reload
```

Open http://127.0.0.1:5173. Vite proxies `/api` to http://127.0.0.1:8000, so local development does not require backend CORS changes. Change the proxy target in `vite.config.ts` if your API uses another port. Credentials and model calls stay on the backend. No environment file is read by the frontend.

```powershell
npm run build
npm run check
npm test
```

`npm run preview` serves the built files for static inspection; the development API proxy is not part of that command. To deploy the build, serve `dist` with a same-origin `/api` reverse proxy that strips the `/api` prefix before forwarding to FastAPI. Configure history fallback to `index.html` if needed.

## Workspace behavior

- Direction: add up to five postings, review clarification questions, revisit answers collected in the current tab, and explicitly confirm the career summary.
- Skills: upload a text-based PDF or paste résumé text, inspect supplied evidence, and save self-assessments separately. Partial skills require a remaining learning need.
- Plan: save study dates, weekly hours and time zone, generate a draft, and inspect its weekly tasks, hours and deliverables. Infeasible drafts show the actual reasons and questions returned by the API.
- Buttons disable during requests. Costly model calls are never retried automatically. API validation, lost sessions, conflicts, model failures and network errors have recovery messages.
- The workspace footer shows model-reported token usage and estimated cost for successful career, résumé, and roadmap calls in the current session.

Only the session identifier is stored in `sessionStorage`. Posting drafts, answers, files and résumé text are held in React memory, not persistent browser storage. Recoverable request errors preserve unsent inputs. Refreshing the page loses those inputs.

## Current API limitations

The implemented checkout has Calendar schedule proposal, approval/rejection and commit routes, and the interface exposes that flow. It has no task-progress or individual posting-edit/delete routes. Calendar schedules are proposed from user-entered availability; the backend does not read existing events or check free/busy conflicts. The app also has no roadmap review endpoint or automatic roadmap revision.

The API cannot return submitted postings or résumé text, the posting count, past question wording, or a résumé-saved flag. On reconnection the interface reloads career state and explains those limits; the collection count is marked unavailable until an add response supplies it. Backend limits remain authoritative for previously saved text. A résumé must be saved again before comparing skills.

The backend invalidates downstream gap/roadmap results when career inputs, the résumé or skill corrections change. The frontend also clears dependent views on mutations. On refresh or a conflict it conservatively requires downstream regeneration instead of displaying potentially stale results. Conflicts reload career state, return to Direction, and require explicit user actions. PDF downloads check the requested roadmap version and reject input changes during rendering.

A roadmap needs at least one confirmed `partial` or `learning_needed` correction. If all assessed skills are sufficient, the interface explains that no learning needs are available to plan. There is no general planner-answer or scope-edit endpoint: edit dates/hours and regenerate for supported decisions; other questions are shown as information.

Sessions live in server memory; server restarts clear them. Use one backend worker. Do not run paid generation calls as an automated test.

## Development previews and checks

In the Vite development server only, these URLs render labeled synthetic fixtures, disconnected from the API:

- `/?preview=direction` — clarification form and indexed posting.
- `/?preview=skills` — evidence rows and a partial-skill answer.
- `/?preview=plan` — populated weekly itinerary.
- `/?preview=infeasible` — a plan needing a constraint decision.

The fixture preview is removed from the production entry path. The normal root URL always uses the real API client. Workflow checks use mocked responses, including session loss and stale-version conflicts. Desktop and mobile layouts were inspected with development fixtures. Live model generation through the finished frontend still requires a manual run with your configured backend.

Typography uses Google Fonts when available, with Georgia and system sans-serif fallbacks. Core layout and functionality do not depend on that font request.


## Roadmap PDF download

A completed draft has a Download roadmap PDF action. The backend renders a fixed notebook template from saved session data; no model call is made. It includes career interests, dates/capacity, confirmed learning needs, weekly tasks, hours, deliverables, assumptions, draft version and page numbers. The PDF is streamed from memory and not retained on disk. Incomplete or stale drafts cannot be downloaded.

Install the updated backend requirements in the Python environment that runs Uvicorn: `python -m pip install -r backend/app/requirements.txt` from the repository root. The export route is `GET /sessions/current/roadmap/export/pdf?roadmap_version=1` with `X-Session-ID`.

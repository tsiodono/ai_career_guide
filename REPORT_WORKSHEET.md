# Project Report Worksheet

> Preparation notes, not submission-ready report prose. The course assignment says AI may not write the report. Use these verified facts and prompts to write the final report in your own words.

## Overview

Write about the need to turn job postings and résumé information into a career direction and actionable learning plan.

Project facts to consider:

- Users add up to five job postings and answer career clarification questions.
- They review and confirm a career summary before the application assesses résumé evidence.
- They correct uncertain skill assessments, set study constraints, and receive a draft roadmap.
- The Plan workflow can propose study sessions and, after explicit approval, create those events in Google Calendar.

## Approach and architecture

Describe how these pieces work together:

- **Frontend:** React and TypeScript screens for Direction, Skills, and Plan; schedule proposal and Calendar actions are part of the Plan flow.
- **Backend:** FastAPI manages session state, workflow versions, validation, and model calls. Session data is held in memory and is cleared on backend restart.
- **LLM roles:** career analyst, gap analyst, planner, and scheduler use separate prompts and structured response schemas.
- **Evidence handling:** résumé PDFs are converted to text; evidence references and quoted résumé excerpts are checked by backend code.
- **Calendar:** local OAuth routes connect to Google Calendar MCP; the refresh token is stored using Windows Credential Manager. The backend discovers MCP tools and calls `create_event` only after approval of the exact proposal.
- **Roadmap export:** a deterministic PDF renderer formats the saved roadmap without another model call.

## Core concept: structured output

Explain these points in your own words:

- The four LLM roles use `responses.parse` with Pydantic result schemas.
- The schemas define fields, allowed states, and consistency rules that make results usable by later workflow steps.
- Natural-language interpretation is useful for comparing varied job descriptions and résumé wording. Deterministic code remains responsible for checks with clear rules, such as dates, study-hour limits, evidence IDs, proposal versions, and availability windows.
- Structured shape does not prove that an interpretation is factually correct; evidence validation and user review remain necessary.

## Other LLM and agent concepts

- **Prompt engineering:** prompts define each role, workflow boundaries, evidence requirements, and output expectations.
- **Multi-agent architecture:** four role-specific model calls run sequentially under a Python orchestrator.
- **Agent turns and context management:** career clarification can span multiple user turns; downstream analyses use confirmed, versioned inputs.
- **Human review:** the user confirms the career summary and skill corrections, then approves or rejects the exact Calendar proposal before event creation.
- **Guardrails and monitoring:** Pydantic validation, source checks, date/time and workload checks, stale-version rejection, explicit approval, and unknown-outcome handling.
- **MCP tool use:** the backend makes a Google Calendar MCP `tools/call` after user approval. The LLM does not choose tools through OpenAI function calling; describe this distinction accurately.
- **Multimodal:** PDF résumé input is text-extracted and the roadmap can be exported as a PDF. The app does not use image understanding, speech, or audio.
- **Not implemented in the working workflow:** embeddings and LLM-as-judge review. Reviewer-related files may exist, but the user-facing workflow does not invoke a judge.

## User scenarios and screenshots

Use one or two scenarios in the report. Development preview URLs use synthetic data and should be labeled as such.

1. **Career direction:** compare postings, answer a clarification question, and review the resulting summary.
   - Screenshot: `frontend` preview `/?preview=direction`.
2. **Résumé and learning plan:** inspect evidence, correct a skill assessment, enter dates and weekly hours, and review a draft roadmap.
   - Screenshots: `/?preview=skills` and `/?preview=plan`.
3. **Calendar scheduling (live demo required):** enter availability, inspect the generated proposal, approve or reject it, then create approved events.
   - Insert a screenshot from the live demo after testing; do not use synthetic fixtures as evidence that events were created.

<!-- Insert your screenshots here, with captions. Clearly label synthetic preview screenshots. -->

## Outcome and limitations

Facts supported by the current code:

- The application includes the career, skill-gap, roadmap, schedule-proposal, approval, and Calendar event-creation workflow.
- Google Calendar conflicts are not checked; events go to the primary calendar and do not include attendees.
- The backend records per-stage model-reported token counts and estimates USD cost using the bundled pricing table.
- Repository code alone does not establish that OAuth or live Calendar event creation succeeded.

### Fill after the live Calendar test

- OAuth connection result: `[record what happened]`
- Proposal reviewed and approved/rejected: `[record result]`
- Event creation result and visible Calendar evidence: `[record result]`
- Any partial or uncertain outcome: `[record result]`
- Usage panel totals, including scheduler proposal call: `[record actual counts/cost or state why unavailable]`

## Usage estimate already calculated

This earlier offline estimate covers a four-call workflow: career clarification, career summary, résumé comparison, and roadmap generation. It excludes the scheduler proposal call now present in the project.

| Stage | Estimated input tokens | Estimated output tokens |
|---|---:|---:|
| Career clarification | 1,776 | 102 |
| Career summary | 1,811 | 278 |
| Résumé comparison | 2,256 | 444 |
| Roadmap generation | 2,851 | 545 |
| **Total** | **8,694** | **1,369** |

- Estimated cost using the previously configured `gpt-6-luna` rate table: **$0.001554**.
- Sensitivity estimate using 3.5–4.5 characters per token: **$0.001383–$0.001777**.
- This is a synthetic, character-based token estimate, not a live API measurement. The current app can report actual token counts for completed stages; the scheduler call adds usage to a full Calendar-enabled experience.

## Reflection prompts

Use your own experience to answer these:

- What did structured output and Pydantic schemas make easier? What took time to learn?
- What did connecting OAuth and Google Calendar MCP teach you about giving an agent access to an external service?
- What prompt wording or result did you revise after testing? What changed?
- Why did you keep confirmation steps in the flow? What risk or confusion could they catch?
- What was difficult about adding usage tracking? What does the current estimate leave out?
- What specific frontend design changes would you make next?
- After the Calendar test, what worked, what failed, and what would you improve?

## Current documentation note

The repository README still describes Calendar integration as planned, while the current code includes OAuth, MCP tool discovery, schedule approval, and event creation. Base the report on the current implementation and update the README separately if desired.

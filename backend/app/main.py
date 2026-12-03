"""FastAPI entry point for the AI Career Guide demo."""

from copy import deepcopy
from datetime import date, datetime, timezone
import json
import logging
import os
from html import escape
from secrets import token_urlsafe
from threading import RLock
from typing import Any
from uuid import uuid4
from zoneinfo import ZoneInfo

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException, UploadFile, File, Query, Response
from fastapi.responses import RedirectResponse
from openai import APITimeoutError, OpenAI, OpenAIError
from openai.types.responses import ResponseUsage
from pydantic import ValidationError as PydanticValidationError

from app.agents.gap_analyst import GapAnalysisValidationError, analyze_gap
from app.agents.planner import create_roadmap, RoadmapValidationError
from app.resume_pdf import MAX_PDF_BYTES, ResumePDFError, extract_resume_text
from app.roadmap_pdf import render_roadmap_pdf
from app.usage import calculate_usage_cost
from app.google_calendar_mcp import (
    CalendarMCPError,
    CalendarMCPUnknownOutcome,
    begin_oauth,
    create_calendar_event,
    finish_oauth,
    list_tools,
)
from app.agents.scheduler import ScheduleValidationError, create_schedule_proposal
from app.agents.career_analyst import (CareerAnalysisValidationError,analyze_career_interests)
from app.schemas import (
    GapAnalysisWithResearch, RoadmapDraft, SkillCorrection,
    CareerAnalysisResult,
    CareerAnalysisState,
    CareerAnswersInput,
    CareerConfirmationInput,
    ConfirmedCareerSummary,
    JobPostingInput,
    ResumeInput,
    GapState,
    GapRunInput,
    GapCorrectionsInput,
    RoadmapRunInput, 
    RoadmapState,
    PlanningConstraints,
    SchedulerInput,
    ScheduleProposal,
    ScheduleProposalRecord,
    ScheduleState,
    ScheduleApprovalRequest,
    ScheduleExecutionResult,
    CommitApprovedScheduleArgs,
    UsageStage,
    UsageStageName,
    UsageSummary,
)

load_dotenv()
logger = logging.getLogger(__name__)

client = OpenAI(timeout=30.0, max_retries=0)
MODEL_NAME = os.getenv("OPENAI_MODEL")
if not MODEL_NAME:
    raise RuntimeError("OPENAI_MODEL is missing from the environment.")

app = FastAPI(
    title="AI Career Guide API",
    description="Backend API for the single-user career roadmap demo.",
    version="0.1.0",
)

MAX_JOB_POSTINGS = 5
MAX_JOB_TEXT_CHARACTERS = 50_000
sessions: dict[str, dict[str, Any]] = {}

session_lock = RLock()


def require_session(session_id: str) -> dict[str, Any]:
    session = sessions.get(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found")
    return session


def get_current_session(
    x_session_id: str = Header(..., alias="X-Session-ID"),
) -> str:
    with session_lock:
        require_session(x_session_id)
    return x_session_id


def usage_summary(session: dict[str, Any]) -> UsageSummary:
    calls = session.get("usage_calls", [])
    groups: dict[tuple[UsageStageName, str], list[ResponseUsage]] = {}
    for call in calls:
        groups.setdefault((call["stage"], call["model"]), []).append(call["usage"])

    stages = []
    for (stage, model), usages in groups.items():
        stages.append(UsageStage(
            stage=stage,
            model=model,
            calls=len(usages),
            input_tokens=sum(item.input_tokens for item in usages),
            cached_input_tokens=sum(
                getattr(getattr(item, "input_tokens_details", None), "cached_tokens", 0) or 0
                for item in usages
            ),
            output_tokens=sum(item.output_tokens for item in usages),
            reasoning_tokens=sum(
                getattr(getattr(item, "output_tokens_details", None), "reasoning_tokens", 0) or 0
                for item in usages
            ),
            cost_usd=calculate_usage_cost([(model, item) for item in usages]),
        ))

    all_usage = [(call["model"], call["usage"]) for call in calls]
    return UsageSummary(
        calls=len(calls),
        input_tokens=sum(item.input_tokens for _, item in all_usage),
        cached_input_tokens=sum(
            getattr(getattr(item, "input_tokens_details", None), "cached_tokens", 0) or 0
            for _, item in all_usage
        ),
        output_tokens=sum(item.output_tokens for _, item in all_usage),
        reasoning_tokens=sum(
            getattr(getattr(item, "output_tokens_details", None), "reasoning_tokens", 0) or 0
            for _, item in all_usage
        ),
        cost_usd=calculate_usage_cost(all_usage),
        by_stage=stages,
    )


def usage_recorder(session: dict[str, Any], stage: UsageStageName):
    def record(model: str, usage: ResponseUsage) -> None:
        with session_lock:
            session.setdefault("usage_calls", []).append({
                "stage": stage,
                "model": model,
                "usage": usage,
            })
    return record


def career_state(session: dict[str, Any]) -> CareerAnalysisState:
    return CareerAnalysisState(
        version=session["career_version"],
        analysis=session.get("career_analysis"),
        confirmed_summary=session.get("confirmed_career_summary"),
        analysis_in_progress=session.get("career_request") is not None,
        usage=usage_summary(session),
    )


def invalidate_career_analysis(session: dict[str, Any]) -> None:
    invalidate_gap(session)
    session.pop("career_analysis", None)
    session.pop("confirmed_career_summary", None)
    session.pop("career_request", None)

def invalidate_gap(session: dict[str, Any]) -> None:
    invalidate_roadmap(session)
    session.pop("gap_analysis", None)
    session.pop("gap_request", None)
    session["gap_corrections"] = {}

def invalidate_roadmap(session: dict[str, Any]) -> None:
    session.pop("roadmap", None)
    session.pop("roadmap_request", None)
    active_schedule = session.get("schedule_proposal")
    if not active_schedule or active_schedule.get("execution_status") != "running":
        session.pop("schedule_proposal", None)
        session.pop("schedule_request", None)


def schedule_state(session: dict[str, Any]) -> ScheduleState:
    record = session.get("schedule_proposal")
    return ScheduleState(
        proposal=ScheduleProposalRecord.model_validate(record) if record else None,
        proposal_in_progress=session.get("schedule_request") is not None,
        usage=usage_summary(session),
    )


def gap_state(session: dict[str, Any]) -> GapState:
    return GapState(version=session.get("gap_version", 0), analysis=session.get("gap_analysis"),
                    corrections=list(session.get("gap_corrections", {}).values()),
                    analysis_in_progress=session.get("gap_request") is not None,
                    usage=usage_summary(session))

@app.get("/sessions/current")
def read_current_session(
    session_id: str = Depends(get_current_session),
) -> dict[str, str]:
    with session_lock:
        require_session(session_id)
    return {"session_id": session_id, "status": "active"}


@app.delete("/sessions/current")
def reset_current_session(
    session_id: str = Depends(get_current_session),
) -> dict[str, str]:
    with session_lock:
        session = require_session(session_id)
        proposal = session.get("schedule_proposal")
        if proposal and proposal.get("execution_status") == "running":
            raise HTTPException(status_code=409, detail="Wait for Calendar event creation to finish before resetting this session.")
        del sessions[session_id]
    return {"status": "deleted"}


@app.get("/health")
def health_check() -> dict[str, str]:
    return {"status": "ok", "timestamp": datetime.now(timezone.utc).isoformat()}


@app.get("/calendar/oauth/start", include_in_schema=False)
def start_calendar_oauth() -> RedirectResponse:
    try:
        return RedirectResponse(begin_oauth(), status_code=302)
    except CalendarMCPError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.get("/calendar/oauth/callback", include_in_schema=False)
def calendar_oauth_callback(
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
) -> dict[str, str]:
    if error:
        raise HTTPException(status_code=400, detail="Google authorization was cancelled or denied.")
    if not code or not state:
        raise HTTPException(status_code=400, detail="Google did not return the required authorization response.")
    try:
        finish_oauth(code, state)
    except CalendarMCPError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"status": "connected", "next": "Open /calendar/mcp/tools to check the connection."}


@app.get("/calendar/mcp/tools")
def read_calendar_mcp_tools() -> dict[str, Any]:
    """Read-only MCP connection check; does not execute any Calendar tools."""
    try:
        tools = list_tools()
    except CalendarMCPError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return {"status": "connected", "server": "Google Calendar MCP", "tools": tools}


def calendar_event_arguments(event: dict[str, Any]) -> dict[str, str]:
    zone = ZoneInfo(event["time_zone"])
    local_start = datetime.fromisoformat(event["start_at"]).astimezone(zone)
    local_end = datetime.fromisoformat(event["end_at"]).astimezone(zone)
    return {
        "summary": event["title"],
        "description": escape(event["details"]),
        "startTime": local_start.replace(tzinfo=None).isoformat(timespec="seconds"),
        "endTime": local_end.replace(tzinfo=None).isoformat(timespec="seconds"),
        "timeZone": event["time_zone"],
        "calendarId": os.getenv("GOOGLE_CALENDAR_ID", "").strip() or "primary",
    }


def calendar_event_details(result: dict[str, Any]) -> tuple[str | None, str | None]:
    candidates = [result.get("structuredContent")]
    candidates.extend(item.get("text") for item in result.get("content", []) if item.get("text"))
    for candidate in candidates:
        if isinstance(candidate, str):
            try:
                candidate = json.loads(candidate)
            except ValueError:
                continue
        if not isinstance(candidate, dict):
            continue
        for item in (candidate, candidate.get("event"), candidate.get("resource")):
            if isinstance(item, dict) and (item.get("id") or item.get("htmlLink")):
                return item.get("id"), item.get("htmlLink")
    return None, None


@app.get("/sessions/current/schedule", response_model=ScheduleState)
def read_schedule(session_id: str = Depends(get_current_session)) -> ScheduleState:
    with session_lock:
        return schedule_state(require_session(session_id))


@app.post("/sessions/current/schedule/proposal", response_model=ScheduleState)
def propose_schedule(request: SchedulerInput, session_id: str = Depends(get_current_session)) -> ScheduleState:
    with session_lock:
        session = require_session(session_id)
        roadmap = session.get("roadmap")
        constraints = session.get("planning_constraints")
        if (roadmap is None or roadmap.get("status") != "ready_for_review"
                or request.roadmap_version != session.get("roadmap_version")):
            raise HTTPException(status_code=409, detail="Generate a current, reviewable roadmap first.")
        if constraints is None:
            raise HTTPException(status_code=409, detail="Save planning constraints before scheduling.")
        if request.selected_roadmap_weeks > len(roadmap["weeks"]):
            raise HTTPException(status_code=400, detail="Selected weeks exceed the current roadmap.")
        if (request.schedule_start_date < date.fromisoformat(constraints["start_date"])
                or request.schedule_start_date > date.fromisoformat(constraints["target_completion_date"])
                or request.time_zone != constraints["time_zone"]):
            raise HTTPException(status_code=400, detail="Use a start date and time zone from the saved planning constraints.")
        if session.get("schedule_request"):
            raise HTTPException(status_code=409, detail="Schedule proposal generation is already running.")
        session.pop("schedule_proposal", None)
        request_id = str(uuid4())
        session["schedule_request"] = request_id
        proposal_version = session.get("schedule_proposal_version", 0) + 1
        roadmap_snapshot = deepcopy(roadmap)
    try:
        proposal = create_schedule_proposal(
            client, MODEL_NAME, roadmap_snapshot, request, proposal_version,
            on_usage=usage_recorder(session, "scheduler"),
        )
    except (OpenAIError, ValueError) as exc:
        with session_lock:
            if session.get("schedule_request") == request_id:
                session.pop("schedule_request")
        logger.error("Schedule proposal failed (error_type=%s, upstream_status=%s, request_id=%s)",
                     type(exc).__name__, getattr(exc, "status_code", None), getattr(exc, "request_id", None))
        raise HTTPException(status_code=504 if isinstance(exc, APITimeoutError) else 502,
                            detail="Schedule proposal failed; adjust availability or retry.") from exc
    with session_lock:
        if (sessions.get(session_id) is not session or session.get("schedule_request") != request_id
                or session.get("roadmap_version") != request.roadmap_version):
            raise HTTPException(status_code=409, detail="Roadmap inputs changed while making the schedule.")
        session["schedule_proposal_version"] = proposal_version
        session["schedule_proposal"] = ScheduleProposalRecord(
            proposal_id=str(uuid4()),
            proposal=proposal,
            approval_status="pending",
            approved_at=None,
            execution_status="not_started",
            execution_results=[],
        ).model_dump(mode="json")
        session.pop("schedule_request")
        return schedule_state(session)


@app.put("/sessions/current/schedule/approval", response_model=ScheduleState)
def approve_schedule(request: ScheduleApprovalRequest, session_id: str = Depends(get_current_session)) -> ScheduleState:
    with session_lock:
        session = require_session(session_id)
        record = session.get("schedule_proposal")
        if (record is None or record["proposal_id"] != request.proposal_id
                or record["proposal"]["proposal_version"] != request.proposal_version
                or record["proposal"]["status"] != "ready_for_confirmation"):
            raise HTTPException(status_code=409, detail="Reload and review the current schedule proposal.")
        if record["execution_status"] != "not_started":
            raise HTTPException(status_code=409, detail="This schedule has already entered execution.")
        if record["approval_status"] != "pending":
            raise HTTPException(status_code=409, detail="This proposal has already been approved or rejected.")
        if request.decision == "approve":
            record["approval_status"] = "approved"
            record["approved_at"] = datetime.now(timezone.utc).isoformat()
        else:
            record["approval_status"] = "rejected"
        return schedule_state(session)


@app.post("/sessions/current/schedule/commit", response_model=ScheduleState)
def commit_approved_schedule(request: CommitApprovedScheduleArgs,
                             session_id: str = Depends(get_current_session)) -> ScheduleState:
    with session_lock:
        session = require_session(session_id)
        record = session.get("schedule_proposal")
        if record is None or record["proposal_id"] != request.proposal_id:
            raise HTTPException(status_code=404, detail="Schedule proposal not found.")
        if record["approval_status"] != "approved":
            raise HTTPException(status_code=409, detail="Approve this exact proposal before creating events.")
        if record["execution_status"] != "not_started":
            raise HTTPException(status_code=409, detail="This proposal has already been submitted; do not retry it.")
        proposal = record["proposal"]
        if (proposal["roadmap_version"] != session.get("roadmap_version")
                or proposal["proposal_version"] != session.get("schedule_proposal_version")):
            raise HTTPException(status_code=409, detail="This approved schedule is stale. Generate and approve a new proposal.")
        record["execution_status"] = "running"
        events = deepcopy(proposal["events"])

    results = []
    outcome_unknown = False
    for index, event in enumerate(events):
        try:
            tool_result = create_calendar_event(calendar_event_arguments(event))
            event_id, event_url = calendar_event_details(tool_result)
            if not event_id and not event_url:
                raise CalendarMCPUnknownOutcome(
                    "Google returned no event identifier or link. Check Calendar before taking further action."
                )
            results.append(ScheduleExecutionResult(
                event_index=index,
                task_ids=event["task_ids"],
                status="created",
                event_id=event_id,
                event_url=event_url,
            ).model_dump(mode="json"))
        except CalendarMCPUnknownOutcome as exc:
            outcome_unknown = True
            results.append(ScheduleExecutionResult(
                event_index=index,
                task_ids=event["task_ids"],
                status="unknown",
                message=str(exc),
            ).model_dump(mode="json"))
            break
        except CalendarMCPError as exc:
            results.append(ScheduleExecutionResult(
                event_index=index,
                task_ids=event["task_ids"],
                status="failed",
                message=str(exc)[:500],
            ).model_dump(mode="json"))
        except Exception as exc:
            logger.error("Unexpected Calendar MCP write failure (error_type=%s)", type(exc).__name__)
            outcome_unknown = True
            results.append(ScheduleExecutionResult(
                event_index=index,
                task_ids=event["task_ids"],
                status="unknown",
                message="The app could not confirm whether Google created this event. Check Calendar before retrying.",
            ).model_dump(mode="json"))
            break

    with session_lock:
        current = session.get("schedule_proposal")
        if sessions.get(session_id) is not session or current is None or current["proposal_id"] != request.proposal_id:
            raise HTTPException(status_code=409, detail="Session changed while sending the approved schedule.")
        current["execution_results"] = results
        if outcome_unknown:
            current["execution_status"] = "unknown"
        elif all(item["status"] == "created" for item in results):
            current["execution_status"] = "complete"
        else:
            current["execution_status"] = "partial"
        return schedule_state(session)


@app.post("/sessions", status_code=201)
def create_session() -> dict[str, str]:
    session_id = token_urlsafe(16)
    with session_lock:
        sessions[session_id] = {
            "job_postings": [],
            "career_version": 0,
            "career_questions": {},
            "career_answers": {},
            "usage_calls": [],
        }
    return {"session_id": session_id}


@app.post("/sessions/current/job-postings")
def add_job_posting(
    posting: JobPostingInput,
    session_id: str = Depends(get_current_session),
) -> dict[str, int]:
    document_id = str(uuid4())
    document = {
        "document_id": document_id,
        "text": posting.text.replace("\r\n", "\n").strip(),
    }
    with session_lock:
        session = require_session(session_id)
        postings = session["job_postings"]
        if len(postings) >= MAX_JOB_POSTINGS:
            raise HTTPException(status_code=400, detail="Use at most five job postings.")
        text_size = sum(len(saved["text"]) for saved in [*postings, document])
        if text_size > MAX_JOB_TEXT_CHARACTERS:
            raise HTTPException(
                status_code=413,
                detail="Job postings exceed the total limit of 50,000 text characters.",
            )
        postings.append(document)
        invalidate_career_analysis(session)
        session["career_questions"].clear()
        session["career_answers"].clear()
        return {"saved_count": len(postings)}


@app.get("/sessions/current/career-analysis", response_model=CareerAnalysisState)
def read_career_analysis(
    session_id: str = Depends(get_current_session),
) -> CareerAnalysisState:
    with session_lock:
        return career_state(require_session(session_id))


@app.post("/sessions/current/career-analysis", response_model=CareerAnalysisState)
def create_career_analysis(
    request: CareerAnswersInput,
    session_id: str = Depends(get_current_session),
) -> CareerAnalysisState:
    with session_lock:
        session = require_session(session_id)
        if not session["job_postings"]:
            raise HTTPException(status_code=400, detail="Add at least one job posting first.")
        if request.version != session["career_version"]:
            raise HTTPException(status_code=409, detail="Reload the current career analysis version.")
        if session.get("career_request") is not None:
            raise HTTPException(status_code=409, detail="Career analysis is already running.")

        questions = session["career_questions"]
        if request.answers and not questions:
            raise HTTPException(status_code=409, detail="Run career analysis before submitting answers.")
        if any(answer.question_id not in questions for answer in request.answers):
            raise HTTPException(status_code=400, detail="An answer refers to a question that was not asked.")

        for answer in request.answers:
            session["career_answers"][answer.question_id] = {
                "question_id": answer.question_id,
                "question": questions[answer.question_id],
                "answer": answer.answer,
            }
        invalidate_career_analysis(session)
        request_id = str(uuid4())
        session["career_request"] = request_id
        job_postings = deepcopy(session["job_postings"])
        user_answers = deepcopy(list(session["career_answers"].values()))
        remaining_questions = max(0, 6 - len(user_answers))

    try:
        result = analyze_career_interests(
            client=client,
            model=MODEL_NAME,
            job_postings=job_postings,
            user_answers=user_answers,
            remaining_questions=remaining_questions,
            on_usage=usage_recorder(session, "career_analysis"),
        )
    except (OpenAIError, ValueError) as exc:
        with session_lock:
            if session.get("career_request") == request_id:
                session.pop("career_request")
        logger.error(
            "Career analysis failed (error_type=%s, upstream_status=%s, request_id=%s, validation_detail=%s)",
            type(exc).__name__,
            getattr(exc, "status_code", None),
            getattr(exc, "request_id", None),
            str(exc) if isinstance(exc, CareerAnalysisValidationError) else None,
        )
        timed_out = isinstance(exc, APITimeoutError)
        raise HTTPException(
            status_code=504 if timed_out else 502,
            detail=(
                "Career analysis timed out. Your inputs are saved; please retry."
                if timed_out else
                "Career analysis failed to return a valid result. Your inputs are saved; please retry."
            ),
        ) from exc

    with session_lock:
        if sessions.get(session_id) is not session or session.get("career_request") != request_id:
            raise HTTPException(
                status_code=409,
                detail="The session or job postings changed during analysis. Run it again.",
            )
        version = session["career_version"] + 1
        # Model question IDs can repeat in later turns; issue stable IDs here.
        for index, question in enumerate(result.questions, start=1):
            question.id = f"career-v{version}-q{index}"
            session["career_questions"][question.id] = question.question
        session["career_version"] = version
        session["career_analysis"] = result.model_dump(mode="json")
        session.pop("career_request")
        return career_state(session)


@app.post(
    "/sessions/current/career-analysis/confirm",
    response_model=ConfirmedCareerSummary,
)
def confirm_career_analysis(
    request: CareerConfirmationInput,
    session_id: str = Depends(get_current_session),
) -> ConfirmedCareerSummary:
    with session_lock:
        session = require_session(session_id)
        if request.version != session["career_version"]:
            raise HTTPException(status_code=409, detail="Only the current career version can be confirmed.")
        analysis = session.get("career_analysis")
        if analysis is None or analysis["status"] != "ready_to_confirm":
            raise HTTPException(status_code=409, detail="A ready career summary is required before confirmation.")
        existing = session.get("confirmed_career_summary")
        if existing is not None:
            return ConfirmedCareerSummary.model_validate(existing)
        result = CareerAnalysisResult.model_validate(analysis)
        if result.summary is None:
            raise HTTPException(status_code=409, detail="A ready career summary is required before confirmation.")
        confirmation = ConfirmedCareerSummary(
            version=request.version,
            summary=result.summary,
            confirmed_at=datetime.now(timezone.utc),
        )
        session["confirmed_career_summary"] = confirmation.model_dump(mode="json")
        return confirmation

@app.put("/sessions/current/resume", response_model=GapState)
def put_resume(request: ResumeInput, session_id: str = Depends(get_current_session)) -> GapState:
    with session_lock:
        session = require_session(session_id)
        session["resume"] = {"document_id": str(uuid4()), "excerpt_id": "resume-text", "text": request.text.replace("\r\n", "\n").strip()}
        invalidate_gap(session)
        return gap_state(session)

@app.put("/sessions/current/resume/pdf", response_model=GapState)
async def upload_resume_pdf(
    file: UploadFile = File(...),
    session_id: str = Depends(get_current_session),
) -> GapState:
    try:
        data = await file.read(MAX_PDF_BYTES + 1)
    finally:
        await file.close()
    if len(data) > MAX_PDF_BYTES:
        raise HTTPException(status_code=413, detail="PDF exceeds the 5 MB limit.")
    try:
        text = extract_resume_text(data)
    except ResumePDFError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return put_resume(ResumeInput(text=text), session_id)


@app.get("/sessions/current/gap-analysis", response_model=GapState)
def read_gap(session_id: str = Depends(get_current_session)) -> GapState:
    with session_lock:
        return gap_state(require_session(session_id))


@app.post("/sessions/current/gap-analysis", response_model=GapState)
def run_gap(request: GapRunInput, session_id: str = Depends(get_current_session)) -> GapState:
    with session_lock:
        session = require_session(session_id)
        career = session.get("confirmed_career_summary")
        if career is None or career["version"] != request.career_version:
            raise HTTPException(status_code=409, detail="Confirm the current career summary first.")
        if not session.get("resume"):
            raise HTTPException(status_code=400, detail="Add a resume first.")
        if session.get("gap_request"):
            raise HTTPException(status_code=409, detail="Gap analysis is already running.")
        invalidate_gap(session)
        request_id = str(uuid4())
        session["gap_request"] = request_id
        resume = deepcopy(session["resume"])
        career = deepcopy(career)
    try:
        result = analyze_gap(
            client, MODEL_NAME, career, resume,
            on_usage=usage_recorder(session, "gap_analysis"),
        )
    except (OpenAIError, ValueError) as exc:
        with session_lock:
            if session.get("gap_request") == request_id:
                session.pop("gap_request")
        # Log diagnostic categories without model output or resume contents.
        validation_detail = str(exc) if isinstance(exc, GapAnalysisValidationError) else None
        schema_errors = None
        if isinstance(exc, PydanticValidationError):
            schema_errors = [
                {"type": error["type"], "loc": error["loc"]}
                for error in exc.errors(include_input=False, include_context=False)
            ]
        logger.error(
            "Gap analysis failed (error_type=%s, upstream_status=%s, request_id=%s, validation_detail=%s, schema_errors=%s)",
            type(exc).__name__, getattr(exc, "status_code", None),
            getattr(exc, "request_id", None), validation_detail, schema_errors,
        )
        if isinstance(exc, APITimeoutError):
            detail = "Gap analysis timed out. Your resume is saved; retry when ready."
        elif validation_detail:
            detail = f"Gap analysis returned an invalid result: {validation_detail}. Your resume is saved; retry when ready."
        else:
            detail = "Gap analysis failed. Your resume is saved. Check the backend terminal for diagnostic details."
        raise HTTPException(status_code=504 if isinstance(exc, APITimeoutError) else 502, detail=detail) from exc
    with session_lock:
        if sessions.get(session_id) is not session or session.get("gap_request") != request_id:
            raise HTTPException(status_code=409, detail="Inputs changed during gap analysis.")
        session["gap_version"] = session.get("gap_version", 0) + 1
        session["gap_analysis"] = result.model_dump(mode="json")
        session.pop("gap_request")
        return gap_state(session)


@app.put("/sessions/current/gap-analysis/corrections", response_model=GapState)
def correct_gap(request: GapCorrectionsInput, session_id: str = Depends(get_current_session)) -> GapState:
    with session_lock:
        session = require_session(session_id)
        analysis = session.get("gap_analysis")
        if analysis is None or request.gap_version != session.get("gap_version"):
            raise HTTPException(status_code=409, detail="Reload the current gap analysis.")
        allowed = {x["requirement_id"] for x in analysis["user_confirmations_required"]}
        ids = [x.requirement_id for x in request.corrections]
        if len(ids) != len(set(ids)) or not set(ids).issubset(allowed):
            raise HTTPException(status_code=400, detail="Corrections must refer to requested confirmations without duplicates.")
        if request.corrections:
            invalidate_roadmap(session)
        for correction in request.corrections:
            session.setdefault("gap_corrections", {})[correction.requirement_id] = correction.model_dump(mode="json")
        return gap_state(session)

def roadmap_state(session: dict[str, Any]) -> RoadmapState:
    return RoadmapState(version=session.get("roadmap_version", 0), constraints=session.get("planning_constraints"), roadmap=session.get("roadmap"), analysis_in_progress=session.get("roadmap_request") is not None, usage=usage_summary(session))


@app.put("/sessions/current/planning-constraints", response_model=RoadmapState)
def save_planning_constraints(request: PlanningConstraints, session_id: str = Depends(get_current_session)) -> RoadmapState:
    with session_lock:
        session = require_session(session_id)
        session["planning_constraints"] = request.model_dump(mode="json")
        invalidate_roadmap(session)
        return roadmap_state(session)


@app.get("/sessions/current/roadmap", response_model=RoadmapState)
def read_roadmap(session_id: str = Depends(get_current_session)) -> RoadmapState:
    with session_lock:
        return roadmap_state(require_session(session_id))


@app.post("/sessions/current/roadmap", response_model=RoadmapState)
def run_roadmap(request: RoadmapRunInput, session_id: str = Depends(get_current_session)) -> RoadmapState:
    with session_lock:
        session = require_session(session_id)
        gap = session.get("gap_analysis")
        career = session.get("confirmed_career_summary")
        if gap is None or career is None or request.gap_version != session.get("gap_version") or gap["career_summary_version"] != career["version"]:
            raise HTTPException(status_code=409, detail="A current gap analysis and confirmed career summary are required.")
        if session.get("roadmap_request"):
            raise HTTPException(status_code=409, detail="Roadmap generation is already running.")
        if not session.get("planning_constraints"):
            raise HTTPException(status_code=400, detail="Save planning constraints first.")
        corrections = list(session.get("gap_corrections", {}).values())
        required = {item["requirement_id"] for item in gap["user_confirmations_required"]}
        if required != {item["requirement_id"] for item in corrections}:
            raise HTTPException(status_code=409, detail="Answer all requested skill confirmations first.")
        if not any(item["answer"] in ("partial", "learning_needed") for item in corrections):
            raise HTTPException(status_code=409, detail="No learning needs have been confirmed for a roadmap.")
        invalidate_roadmap(session)
        request_id = str(uuid4())
        session["roadmap_request"] = request_id
        career, gap, corrections = deepcopy(career), deepcopy(gap), deepcopy(corrections)
        constraints = PlanningConstraints.model_validate(session["planning_constraints"])
    try:
        result = create_roadmap(
            client, MODEL_NAME, career, gap, request.gap_version, corrections, constraints,
            on_usage=usage_recorder(session, "roadmap"),
        )
    except (OpenAIError, ValueError) as exc:
        with session_lock:
            if session.get("roadmap_request") == request_id:
                session.pop("roadmap_request")
        logger.error("Roadmap generation failed (error_type=%s, upstream_status=%s, request_id=%s, validation_detail=%s)", type(exc).__name__, getattr(exc, "status_code", None), getattr(exc, "request_id", None), str(exc) if isinstance(exc, RoadmapValidationError) else None)
        raise HTTPException(status_code=504 if isinstance(exc, APITimeoutError) else 502, detail="Roadmap generation failed; please retry.") from exc
    with session_lock:
        if sessions.get(session_id) is not session or session.get("roadmap_request") != request_id:
            raise HTTPException(status_code=409, detail="Inputs changed during roadmap generation.")
        session["roadmap_version"] = session.get("roadmap_version", 0) + 1
        session["roadmap"] = result.model_dump(mode="json")
        session.pop("roadmap_request")
        return roadmap_state(session)

@app.get("/sessions/current/roadmap/export/pdf", response_class=Response)
def export_roadmap_pdf(
    roadmap_version: int = Query(..., ge=1),
    session_id: str = Depends(get_current_session),
) -> Response:
    with session_lock:
        session = require_session(session_id)
        saved = session.get("roadmap")
        career = session.get("confirmed_career_summary")
        gap = session.get("gap_analysis")
        if (saved is None or career is None or gap is None
                or roadmap_version != session.get("roadmap_version")
                or saved["status"] != "ready_for_review"
                or saved["career_summary_version"] != career["version"]
                or saved["gap_analysis_version"] != session.get("gap_version")
                or gap["career_summary_version"] != career["version"]):
            raise HTTPException(status_code=409, detail="Generate a current, complete roadmap before downloading its PDF.")
        snapshot = deepcopy({"career": career, "gap": gap, "roadmap": saved,
                             "corrections": list(session.get("gap_corrections", {}).values()),
                             "constraints": session["planning_constraints"]})
    content = render_roadmap_pdf(
        ConfirmedCareerSummary.model_validate(snapshot["career"]),
        GapAnalysisWithResearch.model_validate(snapshot["gap"]),
        [SkillCorrection.model_validate(c) for c in snapshot["corrections"]],
        PlanningConstraints.model_validate(snapshot["constraints"]),
        RoadmapDraft.model_validate(snapshot["roadmap"]), roadmap_version,
    )
    with session_lock:
        if sessions.get(session_id) is not session or session.get("roadmap") is not saved:
            raise HTTPException(status_code=409, detail="Inputs changed while creating the PDF. Generate the current roadmap again.")
    return Response(content=content, media_type="application/pdf", headers={
        "Content-Disposition": f'attachment; filename="ai-career-guide-roadmap-v{roadmap_version}.pdf"',
        "Cache-Control": "no-store",
    })

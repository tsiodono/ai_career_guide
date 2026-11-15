"""FastAPI entry point for the AI Career Guide demo."""

from datetime import datetime, timezone

from fastapi import Depends, FastAPI, Header, HTTPException, Response, status
from pydantic import BaseModel

from secrets import token_urlsafe
from typing import Any
from uuid import uuid4

import os
from dotenv import load_dotenv
from openai import OpenAI

from app.agents.career_analyst import analyze_career_interests
from app.schemas import CareerAnalysisResult

load_dotenv()

client = OpenAI()
MODEL_NAME = os.getenv("OPENAI_MODEL")

if not MODEL_NAME:
    raise RuntimeError("OPENAI_MODEL is missing from the environment.")

app = FastAPI(
    title="AI Career Guide API",
    description="Backend API for the single-user career roadmap demo.",
    version="0.1.0",
)

sessions: dict[str, dict[str, Any]] = {}

def get_current_session(x_session_id: str = Header(..., alias="X-Session-ID"),) -> str:
    if x_session_id not in sessions:
        raise HTTPException(status_code=404, detail="Session not found")
    return x_session_id

@app.get("/sessions/current")
def read_current_session(
    session_id: str = Depends(get_current_session),
) -> dict[str, str]:
    return {"session_id": session_id, "status": "active"}

@app.delete("/sessions/current")
def reset_current_session(
    session_id: str = Depends(get_current_session),
) -> dict[str, str]:
    del sessions[session_id]
    return {"status": "deleted"}


@app.get("/health")
def health_check() -> dict[str,str]:
    """Health check endpoint."""
    return {"status": "ok", "timestamp": datetime.now(timezone.utc).isoformat()}

@app.post("/sessions", status_code=201)
def create_session() -> dict[str, str]:
    session_id = token_urlsafe(16)
    sessions[session_id] = {"job_postings":[]}
    return {"session_id": session_id}



class JobPostingInput(BaseModel):
    text: str

class CareerAnswer(BaseModel):
    question_id: str
    answer: str


class CareerAnswersInput(BaseModel):
    answers: list[CareerAnswer]

@app.post("/sessions/current/job-postings")
def add_job_posting(
    posting: JobPostingInput,
    session_id: str = Depends(get_current_session),
) -> dict[str, int]:
    document_id = str(uuid4())
    paragraphs = [
    paragraph.strip()
    for paragraph in posting.text.split("\n\n")
    if paragraph.strip()
    ]

    sessions[session_id]["job_postings"].append({"document_id": document_id,"excerpts": [
        {
            "excerpt_id": f"{document_id}-p{index}",
            "excerpt": paragraph,
        }
        for index, paragraph in enumerate(paragraphs, start=1)
    ],
    })
    return {"saved_count": len(sessions[session_id]["job_postings"])}

@app.post(
    "/sessions/current/career-analysis",
    response_model=CareerAnalysisResult,
)
def create_career_analysis(
    request: CareerAnswersInput,
    session_id: str = Depends(get_current_session),
) -> CareerAnalysisResult:
    session = sessions[session_id]
    job_postings = sessions["job_postings"]

    if not job_postings:
        raise HTTPException(
            status_code=400,
            detail="Add at least one job posting before running the analysis.",
        )

    previous_analysis = session.get("career_analysis")

    if request.answers and previous_analysis is None:
        raise HTTPException(
            status_code=409,
            detail="Run the Career Analysis first before submitting answers.",
        )

    if request.answers:
        current_question_ids = {
            question["id"] for question in previous_analysis["questions"]
        }
        submitted_ids = {answer.question_id for answer in request.answers}

        if not submitted_ids.issubset(current_question_ids):
            raise HTTPException(
                status_code=400,
                detail="An answer refers to a question that was not asked.",
            )

    saved_answers = session.setdefault("career_answers", {})
    for answer in request.answers:
        saved_answers[answer.question_id] = answer.answer

    user_answers = [
        f"{question_id}: {answer_text}"
        for question_id, answer_text in saved_answers.items()
    ]

    result = analyze_career_interests(
        client=client,
        model=MODEL_NAME,
        job_postings=job_postings,
        user_answers=user_answers
    )

    sessions[session_id]["career_analysis"] = result.model_dump(mode="json")
    return result


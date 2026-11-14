"""FastAPI entry point for the AI Career Guide demo."""

from datetime import datetime, timezone

from fastapi import Depends, FastAPI, Header, HTTPException, Response, status
from pydantic import BaseModel

from secrets import token_urlsafe

app = FastAPI(
    title="AI Career Guide API",
    description="Backend API for the single-user career roadmap demo.",
    version="0.1.0",
)

sessions: dict[str, dict[str, object]] = {}

@app.get("/health")
def health_check() -> dict[str,str]:
    """Health check endpoint."""
    return {"status": "ok", "timestamp": datetime.now(timezone.utc).isoformat()}

@app.post("/sessions", status_code=201)
def create_session() -> dict[str, str]:
    session_id = token_urlsafe(16)
    sessions[session_id] = {}
    return {"session_id": session_id}
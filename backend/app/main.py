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
    sessions[session_id] = {}
    return {"session_id": session_id}
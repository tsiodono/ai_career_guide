"""FastAPI entry point for the AI Career Guide demo."""

from datetime import datetime

from fastapi import Depends, FastAPI, Header, HTTPException, Response, status
from pydantic import BaseModel

app = FastAPI(
    title="AI Career Guide API",
    description="Backend API for the single-user career roadmap demo.",
    version="0.1.0",
)
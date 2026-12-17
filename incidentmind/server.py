"""FastAPI server for the IncidentMind web UI.

Run:  uvicorn incidentmind.server:app --reload
"""

from __future__ import annotations

import random
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import llm
from .agent import IncidentAgent
from .memory import IncidentMemory

STATIC = Path(__file__).resolve().parent.parent / "static"

app = FastAPI(title="IncidentMind")
app.mount("/static", StaticFiles(directory=STATIC), name="static")

memory = IncidentMemory()
agent = IncidentAgent(memory)


class TriageIn(BaseModel):
    alert: str = Field(min_length=5, max_length=4000)
    service: str | None = None
    use_memory: bool = True


class ResolveIn(BaseModel):
    service: str = Field(min_length=1, max_length=100)
    alert: str = Field(min_length=5, max_length=4000)
    root_cause: str = Field(min_length=3, max_length=2000)
    fix: str = Field(min_length=3, max_length=2000)
    resolved_by: str = Field(min_length=1, max_length=100)
    minutes: int | None = Field(default=None, ge=0, le=100000)
    incident_id: str | None = None


class FeedbackIn(BaseModel):
    alert: str = Field(min_length=5, max_length=4000)
    suggestion: str = Field(min_length=1, max_length=8000)
    helpful: bool
    note: str = Field(default="", max_length=2000)


def _fail(exc: Exception) -> HTTPException:
    if isinstance(exc, llm.LLMError):
        return HTTPException(status_code=502, detail=f"LLM error: {exc}")
    return HTTPException(status_code=502, detail=f"Hindsight error: {exc}")


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC / "index.html")


@app.get("/api/status")
def status() -> dict:
    try:
        return {"bank_id": memory.bank_id, "memories": memory.count(), "ok": True}
    except Exception as exc:
        return {"bank_id": memory.bank_id, "memories": None, "ok": False, "error": str(exc)}


@app.post("/api/triage")
def triage(body: TriageIn) -> dict:
    try:
        return agent.triage(body.alert, body.service, body.use_memory).__dict__
    except Exception as exc:
        raise _fail(exc) from exc


@app.post("/api/resolve")
def resolve(body: ResolveIn) -> dict:
    incident_id = body.incident_id or f"INC-{random.randint(3000, 9999)}"
    try:
        memory.retain_resolution(
            incident_id, body.service, body.alert, body.root_cause,
            body.fix, body.resolved_by, body.minutes,
        )
    except Exception as exc:
        raise _fail(exc) from exc
    return {"ok": True, "incident_id": incident_id}


@app.post("/api/feedback")
def feedback(body: FeedbackIn) -> dict:
    try:
        memory.retain_feedback(body.alert, body.suggestion, body.helpful, body.note)
    except Exception as exc:
        raise _fail(exc) from exc
    return {"ok": True}

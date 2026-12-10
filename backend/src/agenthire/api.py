"""HTTP API used by the Next.js app and the local CLI."""

from __future__ import annotations

from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field

from agenthire.mail import DeliveryError, deliver, sync_replies
from agenthire.models import BriefError, Profile


class JobRequest(BaseModel):
    job_description: str
    limit: int = Field(default=8, ge=1, le=15)


class ScoreRequest(BaseModel):
    job_description: str
    name: str
    profile_url: str
    title: str = ""
    company: str = ""
    location: str = ""
    bio: str = ""
    skills: list[str] = Field(default_factory=list)
    evidence: list[str] = Field(default_factory=list)
    stated_years: int | None = None


class FeedbackRequest(BaseModel):
    rating: Literal["good_fit", "bad_fit", "interviewed"]
    reason: str = Field(default="", max_length=500)


class StatusRequest(BaseModel):
    status: Literal["sourced", "shortlisted", "contacted", "replied", "interview", "rejected"]


class ReplyRequest(BaseModel):
    note: str = Field(min_length=1, max_length=500)


def register(app: FastAPI) -> None:
    @app.get("/api/health")
    def health() -> dict:
        return {"status": "ok"}

    @app.get("/api/connectors")
    def connectors(request: Request) -> dict:
        return {"connectors": request.app.state.connector_probe()}

    @app.post("/api/briefs")
    def briefs(body: JobRequest) -> dict:
        from agenthire.brief import extract_brief

        try:
            brief = extract_brief(body.job_description)
        except BriefError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return brief.model_dump()

    @app.post("/api/roles")
    def create_role(body: JobRequest, request: Request) -> dict:
        try:
            return request.app.state.pipeline.find(body.job_description, body.limit)
        except BriefError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/roles")
    def list_roles(request: Request) -> dict:
        return {"roles": request.app.state.pipeline.store.list_roles()}

    @app.get("/api/roles/{role_id}")
    def get_role(role_id: str, request: Request) -> dict:
        try:
            return request.app.state.pipeline.store.get_run(role_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Role not found.") from exc

    @app.post("/api/score")
    def score(body: ScoreRequest, request: Request) -> dict:
        profile = Profile(
            source="pasted",
            external_id=body.profile_url,
            name=body.name,
            profile_url=body.profile_url,
            title=body.title,
            company=body.company,
            location=body.location,
            bio=body.bio,
            skills=body.skills,
            evidence_blobs=body.evidence,
            stated_years=body.stated_years,
        )
        try:
            return request.app.state.pipeline.score_text(body.job_description, profile)
        except BriefError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/candidates/{candidate_id}/feedback")
    def feedback(candidate_id: str, body: FeedbackRequest, request: Request) -> dict:
        try:
            return request.app.state.pipeline.store.add_feedback(
                candidate_id, body.rating, body.reason
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Candidate not found.") from exc

    @app.post("/api/candidates/{candidate_id}/outreach")
    def outreach(candidate_id: str, request: Request) -> dict:
        try:
            return request.app.state.pipeline.draft_for(candidate_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Candidate not found.") from exc

    @app.post("/api/outreach/{outreach_id}/approve")
    def approve(outreach_id: str, request: Request) -> dict:
        try:
            return request.app.state.pipeline.store.approve_outreach(outreach_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Draft not found.") from exc

    @app.post("/api/candidates/{candidate_id}/status")
    def status(candidate_id: str, body: StatusRequest, request: Request) -> dict:
        try:
            return request.app.state.pipeline.store.set_status(candidate_id, body.status)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Candidate not found.") from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/candidates/{candidate_id}/reply")
    def reply(candidate_id: str, body: ReplyRequest, request: Request) -> dict:
        try:
            return request.app.state.pipeline.store.record_reply(candidate_id, body.note)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Candidate not found.") from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/roles/{role_id}/refresh")
    def refresh(role_id: str, request: Request, limit: int = 8) -> dict:
        try:
            return request.app.state.pipeline.refresh(role_id, limit)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Role not found.") from exc
        except BriefError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/pipeline")
    def pipeline(request: Request) -> dict:
        return request.app.state.pipeline.store.pipeline_summary()

    @app.post("/api/gmail/replies")
    def gmail_replies(request: Request) -> JSONResponse:
        client = getattr(request.app.state, "mail_client", None)
        try:
            result = sync_replies(request.app.state.pipeline, client)
        except DeliveryError as exc:
            return JSONResponse(
                status_code=exc.status_code,
                content={"checked": 0, "replies": [], "detail": exc.message},
            )
        return JSONResponse(status_code=200, content=result)

    @app.post("/api/outreach/{outreach_id}/send")
    def send(outreach_id: str, request: Request) -> JSONResponse:
        client = getattr(request.app.state, "mail_client", None)
        try:
            result = deliver(request.app.state.pipeline, outreach_id, client)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Draft not found.") from exc
        except DeliveryError as exc:
            return JSONResponse(
                status_code=exc.status_code,
                content={"sent": False, "detail": exc.message},
            )
        return JSONResponse(status_code=200, content=result)

    @app.post("/mcp")
    async def mcp(request: Request):
        from agenthire.mcp_server import handle_mcp

        try:
            body = await request.json()
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Expected a JSON-RPC object.") from exc
        if not isinstance(body, dict):
            raise HTTPException(status_code=400, detail="Expected a JSON-RPC object.")
        result = handle_mcp(body, request.app.state.pipeline)
        if result is None:
            return Response(status_code=202)
        return JSONResponse(result)

import json

import httpx
from fastapi.testclient import TestClient

from agenthire.config import Settings
from agenthire.connectors import probe_connectors
from agenthire.main import create_app
from agenthire.models import Profile
from agenthire.pipeline import Pipeline
from agenthire.sourcing.base import SourceResult

JD = """
Senior Backend Engineer
Company: Northwind
Location: New York, NY
Onsite, in office.

Requirements
- Python
- PostgreSQL
"""


class FakeSource:
    def __init__(self, name: str, profiles: list[Profile], status: str = "ok", message: str = "ok"):
        self.name = name
        self.profiles = profiles
        self.status = status
        self.message = message

    def search(self, brief, limit: int) -> SourceResult:
        return SourceResult(
            candidates=self.profiles[:limit],
            status=self.status,
            message=self.message,
            query="language:Python",
        )


def _profile(login: str, skills: list[str]) -> Profile:
    return Profile(
        source="github",
        external_id=login,
        name=login,
        profile_url=f"https://github.com/{login}",
        skills=skills,
        bio=" ".join(skills),
        evidence_blobs=[f"Repository work (Python, 2 stars): {' '.join(skills)}"],
        location="New York",
    )


def _client(tmp_path, profiles: list[Profile]) -> TestClient:
    settings = Settings(
        agenthire_db=str(tmp_path / "hire.sqlite"),
        sender_name="Ada Lovelace",
        sender_company="Northwind",
        physical_address="1 Main Street, New York, NY",
    )
    pipeline = Pipeline(
        settings,
        sources=[
            FakeSource("github", profiles, message=f"{len(profiles)} GitHub profiles"),
            FakeSource("apollo", [], status="disconnected", message="Set APOLLO_API_KEY"),
        ],
    )
    app = create_app(pipeline, connector_probe=lambda: [{"id": "github", "name": "GitHub", "state": "limited", "detail": "test"}])
    return TestClient(app)


def test_find_persists_only_people_the_source_returned(tmp_path):
    ada = _profile("ada", ["Python", "PostgreSQL"])
    client = _client(tmp_path, [ada])
    response = client.post("/api/roles", json={"job_description": JD, "limit": 5})
    assert response.status_code == 200
    body = response.json()
    urls = [item["profile_url"] for item in body["candidates"] + body["filtered_out"]]
    assert urls == ["https://github.com/ada"]
    assert body["candidates"][0]["score"] > 0
    assert body["candidates"][0]["evidence"]
    assert (tmp_path / "roles" / body["role"]["id"] / "candidates.json").is_file()

    listed = client.get("/api/roles")
    assert listed.json()["roles"][0]["id"] == body["role"]["id"]
    reloaded = client.get(f"/api/roles/{body['role']['id']}")
    assert reloaded.json()["candidates"][0]["name"] == "ada"
    assert reloaded.json()["sources"][0]["name"] == "github"


def test_empty_source_does_not_invent_candidates(tmp_path):
    response = _client(tmp_path, []).post("/api/roles", json={"job_description": JD})
    assert response.status_code == 200
    assert response.json()["candidates"] == []
    assert response.json()["filtered_out"] == []


def test_short_description_is_rejected(tmp_path):
    response = _client(tmp_path, []).post("/api/roles", json={"job_description": "hello"})
    assert response.status_code == 400


def test_feedback_and_outreach_never_send(tmp_path):
    client = _client(tmp_path, [_profile("ada", ["Python", "PostgreSQL"])])
    created = client.post("/api/roles", json={"job_description": JD}).json()
    candidate_id = created["candidates"][0]["id"]
    rated = client.post(
        f"/api/candidates/{candidate_id}/feedback",
        json={"rating": "good_fit", "reason": "production Python"},
    )
    assert rated.status_code == 200
    assert rated.json()["status"] == "shortlisted"
    draft = client.post(f"/api/candidates/{candidate_id}/outreach")
    assert draft.status_code == 200
    outreach = draft.json()
    assert len(outreach["sequence"]) == 3
    assert outreach["status"] == "draft"
    blocked = client.post(f"/api/outreach/{outreach['id']}/send")
    assert blocked.status_code == 409
    assert blocked.json()["sent"] is False
    approved = client.post(f"/api/outreach/{outreach['id']}/approve")
    assert approved.json()["status"] == "approved"
    still = client.post(f"/api/outreach/{outreach['id']}/send")
    assert still.status_code == 409
    assert "Gmail is not connected" in still.json()["detail"]
    saved = json.loads((tmp_path / "roles" / created["role"]["id"] / "candidates.json").read_text())
    assert saved["candidates"][0]["feedback"]["rating"] == "good_fit"


def _app(tmp_path, profiles: list[Profile], **settings):
    pipeline = Pipeline(
        Settings(agenthire_db=str(tmp_path / "hire.sqlite"), **settings),
        sources=[
            FakeSource("github", profiles, message=f"{len(profiles)} GitHub profiles"),
            FakeSource("apollo", [], status="disconnected", message="Set APOLLO_API_KEY"),
        ],
    )
    app = create_app(pipeline, connector_probe=lambda: [])
    return app, pipeline


def test_refresh_keeps_ratings_and_adds_only_new_people(tmp_path):
    ada = _profile("ada", ["Python", "PostgreSQL"])
    grace = _profile("grace", ["Python", "PostgreSQL"])
    app, pipeline = _app(
        tmp_path,
        [ada],
        sender_name="Ada Lovelace",
        sender_company="Northwind",
        physical_address="1 Main Street, New York, NY",
    )
    client = TestClient(app)
    created = client.post("/api/roles", json={"job_description": JD}).json()
    role_id = created["role"]["id"]
    ada_id = created["candidates"][0]["id"]
    rated = client.post(
        f"/api/candidates/{ada_id}/feedback",
        json={"rating": "good_fit", "reason": "production Python"},
    )
    assert rated.json()["status"] == "shortlisted"
    pipeline.sources[0].profiles = [ada, grace]
    refreshed = client.post(f"/api/roles/{role_id}/refresh")
    assert refreshed.status_code == 200
    body = refreshed.json()
    assert body["added"] == 1
    assert body["skipped"] == 1
    by_name = {item["name"]: item for item in body["candidates"]}
    assert by_name["ada"]["id"] == ada_id
    assert by_name["ada"]["status"] == "shortlisted"
    assert by_name["grace"]["status"] == "sourced"
    again = client.post(f"/api/roles/{role_id}/refresh").json()
    assert again["added"] == 0
    assert again["skipped"] == 2
    assert len(again["candidates"]) == 2


def test_status_reply_and_pipeline_board(tmp_path):
    client = _client(tmp_path, [_profile("ada", ["Python", "PostgreSQL"])])
    created = client.post("/api/roles", json={"job_description": JD}).json()
    candidate_id = created["candidates"][0]["id"]
    moved = client.post(
        f"/api/candidates/{candidate_id}/status",
        json={"status": "interview"},
    )
    assert moved.status_code == 200
    assert moved.json()["status"] == "interview"
    rejected = client.post(
        f"/api/candidates/{candidate_id}/status",
        json={"status": "filtered"},
    )
    assert rejected.status_code == 422
    replied = client.post(
        f"/api/candidates/{candidate_id}/reply",
        json={"note": "Asked about a start date"},
    )
    assert replied.status_code == 200
    assert replied.json()["status"] == "replied"
    assert replied.json()["feedback"]["reason"] == "Asked about a start date"
    board = client.get("/api/pipeline").json()
    assert board["counts"]["replied"] == 1
    assert board["counts"]["interview"] == 0
    assert board["candidates"][0]["name"] == "ada"
    assert board["candidates"][0]["role_created_at"]
    assert board["filtered_count"] == 0


def test_send_one_gmail_step_and_refuse_without_a_mailbox(tmp_path):
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        assert b"test-token" not in request.content
        return httpx.Response(200, json={"id": f"msg_{len(calls)}"})

    ada = _profile("ada", ["Python", "PostgreSQL"])
    ada.email = "ada@example.com"
    app, _pipeline = _app(
        tmp_path,
        [ada],
        sender_name="Ada Lovelace",
        sender_company="Northwind",
        physical_address="1 Main Street, New York, NY",
        gmail_access_token="test-token",
        gmail_send_url="https://gmail.example/send",
    )
    app.state.mail_client = httpx.Client(transport=httpx.MockTransport(handler))
    client = TestClient(app)
    created = client.post("/api/roles", json={"job_description": JD}).json()
    candidate_id = created["candidates"][0]["id"]
    outreach_id = client.post(f"/api/candidates/{candidate_id}/outreach").json()["id"]
    blocked = client.post(f"/api/outreach/{outreach_id}/send")
    assert blocked.status_code == 409
    assert calls == []
    client.post(f"/api/outreach/{outreach_id}/approve")
    sent = client.post(f"/api/outreach/{outreach_id}/send")
    assert sent.status_code == 200
    assert sent.json()["step"] == 1
    assert sent.json()["candidate"]["status"] == "contacted"
    assert len(calls) == 1
    assert calls[0].headers["authorization"] == "Bearer test-token"
    assert str(calls[0].url) == "https://gmail.example/send"
    follow_up = client.post(f"/api/outreach/{outreach_id}/send")
    assert follow_up.status_code == 200
    assert follow_up.json()["step"] == 2
    assert len(calls) == 2


def test_send_does_not_call_gmail_without_a_public_email_or_placeholders(tmp_path):
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(200, json={"id": "msg"})

    ada = _profile("ada", ["Python", "PostgreSQL"])
    app, _pipeline = _app(
        tmp_path,
        [ada],
        gmail_access_token="test-token",
        gmail_send_url="https://gmail.example/send",
    )
    app.state.mail_client = httpx.Client(transport=httpx.MockTransport(handler))
    client = TestClient(app)
    created = client.post("/api/roles", json={"job_description": JD}).json()
    candidate_id = created["candidates"][0]["id"]
    outreach_id = client.post(f"/api/candidates/{candidate_id}/outreach").json()["id"]
    client.post(f"/api/outreach/{outreach_id}/approve")
    blocked = client.post(f"/api/outreach/{outreach_id}/send")
    assert blocked.status_code == 409
    assert "placeholders" in blocked.json()["detail"]
    assert calls == []


def test_gmail_refusal_is_not_recorded_and_hides_the_token(tmp_path):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": {"message": "bad test-token"}})

    ada = _profile("ada", ["Python", "PostgreSQL"])
    ada.email = "ada@example.com"
    app, _pipeline = _app(
        tmp_path,
        [ada],
        sender_name="Ada Lovelace",
        sender_company="Northwind",
        physical_address="1 Main Street, New York, NY",
        gmail_access_token="test-token",
        gmail_send_url="https://gmail.example/send",
    )
    app.state.mail_client = httpx.Client(transport=httpx.MockTransport(handler))
    client = TestClient(app)
    created = client.post("/api/roles", json={"job_description": JD}).json()
    candidate_id = created["candidates"][0]["id"]
    outreach_id = client.post(f"/api/candidates/{candidate_id}/outreach").json()["id"]
    client.post(f"/api/outreach/{outreach_id}/approve")
    refused = client.post(f"/api/outreach/{outreach_id}/send")
    assert refused.status_code == 502
    assert "test-token" not in refused.json()["detail"]
    saved = client.get(f"/api/roles/{created['role']['id']}").json()
    assert saved["candidates"][0]["status"] == "sourced"
    assert saved["candidates"][0]["outreach"]["sent_steps"] == []


def test_mcp_lists_tools_and_scores_without_adding_people(tmp_path):
    client = _client(tmp_path, [])
    init = client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "initialize"})
    assert init.status_code == 200
    assert init.json()["result"]["serverInfo"]["name"] == "agenthire"
    tools = client.post("/mcp", json={"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    names = [tool["name"] for tool in tools.json()["result"]["tools"]]
    assert "find_candidates" in names
    assert "draft_outreach" in names
    note = client.post(
        "/mcp",
        json={"jsonrpc": "2.0", "method": "notifications/initialized"},
    )
    assert note.status_code == 202
    scored = client.post(
        "/mcp",
        json={
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {
                "name": "score_candidate",
                "arguments": {
                    "job_description": JD,
                    "name": "Ada",
                    "profile_url": "https://github.com/ada",
                    "skills": ["Python", "PostgreSQL"],
                    "bio": "Python and PostgreSQL",
                    "evidence": ["Repository api (Python, 1 stars): PostgreSQL"],
                },
            },
        },
    )
    assert scored.status_code == 200
    assert scored.json()["result"]["isError"] is False
    found = client.post(
        "/mcp",
        json={
            "jsonrpc": "2.0",
            "id": 4,
            "method": "tools/call",
            "params": {
                "name": "find_candidates",
                "arguments": {"job_description": JD, "limit": 5},
            },
        },
    )
    text = found.json()["result"]["content"][0]["text"]
    assert "No one passed" in text or "Shortlist" in text
    names = [
        tool["name"]
        for tool in client.post(
            "/mcp", json={"jsonrpc": "2.0", "id": 5, "method": "tools/list"}
        ).json()["result"]["tools"]
    ]
    assert "pipeline" in names
    assert "refresh_role" in names


def test_connector_probe_reports_token_state():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"resources": {"search": {"limit": 30, "remaining": 12}}})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    public = probe_connectors(Settings(github_token=""), client)
    authed = probe_connectors(Settings(github_token="ghp_test"), client)
    by_id = {item["id"]: item for item in public}
    assert by_id["github"]["state"] == "limited"
    assert by_id["apollo"]["state"] == "off"
    assert by_id["gmail"]["state"] == "off"
    assert "approving a draft does not send" in by_id["gmail"]["detail"]
    assert {item["id"]: item["state"] for item in authed}["github"] == "ready"
    gmail = probe_connectors(Settings(gmail_access_token="ya29.test"), client)
    gmail_row = {item["id"]: item for item in gmail}["gmail"]
    assert gmail_row["state"] == "ready"
    assert "ya29.test" not in gmail_row["detail"]
    assert "approving a draft does not send" in gmail_row["detail"].lower()

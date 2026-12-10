import httpx
from fastapi.testclient import TestClient
from test_api import JD, _app, _client, _profile


def _sent_app(tmp_path, handler):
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
        gmail_api="https://gmail.example/me",
    )
    app.state.mail_client = httpx.Client(transport=httpx.MockTransport(handler))
    client = TestClient(app)
    created = client.post("/api/roles", json={"job_description": JD}).json()
    candidate_id = created["candidates"][0]["id"]
    outreach_id = client.post(f"/api/candidates/{candidate_id}/outreach").json()["id"]
    client.post(f"/api/outreach/{outreach_id}/approve")
    return client, created, candidate_id


def test_reply_check_is_off_without_a_token(tmp_path):
    client = _client(tmp_path, [_profile("ada", ["Python", "PostgreSQL"])])
    response = client.post("/api/gmail/replies")
    assert response.status_code == 409
    assert "Gmail is not connected" in response.json()["detail"]
    assert response.json()["replies"] == []


def test_reply_snippet_is_stored_and_a_token_is_not(tmp_path):
    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.endswith("/send"):
            assert b"test-token" not in request.content
            return httpx.Response(200, json={"id": "msg_1"})
        if path.endswith("/messages/msg_1"):
            return httpx.Response(200, json={"id": "msg_1", "threadId": "thr_1"})
        if path.endswith("/threads/thr_1"):
            return httpx.Response(
                200,
                json={
                    "messages": [
                        {"id": "msg_1", "labelIds": ["SENT"], "snippet": "Hello"},
                        {
                            "id": "msg_2",
                            "labelIds": ["INBOX"],
                            "snippet": "Thursday works, and test-token should not be saved.",
                        },
                    ]
                },
            )
        return httpx.Response(404, json={"error": {"message": "missing"}})

    client, created, candidate_id = _sent_app(tmp_path, handler)
    role_id = created["role"]["id"]
    outreach_id = client.get(f"/api/roles/{role_id}").json()["candidates"][0]["outreach"]["id"]
    assert client.post(f"/api/outreach/{outreach_id}/send").status_code == 200
    synced = client.post("/api/gmail/replies")
    assert synced.status_code == 200
    body = synced.json()
    assert body["checked"] == 1
    assert body["replies"][0]["note"] == "Reply found in the Gmail thread."
    assert "test-token" not in body["replies"][0]["note"]
    person = client.get(f"/api/roles/{role_id}").json()["candidates"][0]
    assert person["id"] == candidate_id
    assert person["status"] == "replied"
    assert person["feedback"]["reason"] == "Reply found in the Gmail thread."
    again = client.post("/api/gmail/replies")
    assert again.status_code == 200
    assert again.json()["checked"] == 0
    assert again.json()["replies"] == []


def test_a_thread_with_only_the_sent_note_is_not_a_reply(tmp_path):
    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.endswith("/send"):
            return httpx.Response(200, json={"id": "msg_1"})
        if path.endswith("/messages/msg_1"):
            return httpx.Response(200, json={"id": "msg_1", "threadId": "thr_1"})
        if path.endswith("/threads/thr_1"):
            return httpx.Response(
                200,
                json={"messages": [{"id": "msg_1", "labelIds": ["SENT"], "snippet": "Hello"}]},
            )
        return httpx.Response(404, json={})

    client, created, _candidate_id = _sent_app(tmp_path, handler)
    role_id = created["role"]["id"]
    outreach_id = client.get(f"/api/roles/{role_id}").json()["candidates"][0]["outreach"]["id"]
    assert client.post(f"/api/outreach/{outreach_id}/send").status_code == 200
    synced = client.post("/api/gmail/replies")
    assert synced.status_code == 200
    assert synced.json() == {"checked": 1, "replies": []}
    assert client.get(f"/api/roles/{role_id}").json()["candidates"][0]["status"] == "contacted"

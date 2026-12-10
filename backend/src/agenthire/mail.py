"""Send one approved outreach step through the Gmail API.

Nothing is sent unless the draft is approved, the sender placeholders are
filled, the profile has a public email, and GMAIL_ACCESS_TOKEN is set.
"""

from __future__ import annotations

import base64
from email.message import EmailMessage

import httpx

from agenthire.config import Settings
from agenthire.outreach import next_unsent_step, send_block_reason
from agenthire.pipeline import Pipeline


class DeliveryError(Exception):
    def __init__(self, message: str, status_code: int = 409):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def deliver(pipeline: Pipeline, outreach_id: str, client: httpx.Client | None = None) -> dict:
    draft = pipeline.store.get_outreach(outreach_id)
    candidate = pipeline.store.get_candidate(draft["candidate_id"])
    settings = pipeline.settings
    reason = send_block_reason(
        draft["status"],
        draft["sequence"],
        gmail_connected=bool(settings.gmail_access_token),
        recipient=candidate.get("email"),
        sent_steps=draft.get("sent_steps") or [],
    )
    if reason:
        raise DeliveryError(reason, 409)
    step = next_unsent_step(draft["sequence"], draft.get("sent_steps") or [])
    if step is None:
        raise DeliveryError("Every step in this sequence was already sent.", 409)
    owns_client = client is None
    client = client or httpx.Client(timeout=20)
    try:
        gmail_id = post_gmail(settings, client, candidate["email"], step)
    except httpx.HTTPError as exc:
        raise DeliveryError(
            f"Gmail request failed ({exc.__class__.__name__}). Nothing was sent.",
            502,
        ) from exc
    finally:
        if owns_client:
            client.close()
    return pipeline.store.mark_step_sent(outreach_id, int(step["step"]), gmail_id)


def post_gmail(settings: Settings, client: httpx.Client, recipient: str, step: dict) -> str:
    message = EmailMessage()
    message["To"] = recipient
    message["Subject"] = step.get("subject") or "Hello"
    if settings.sender_name:
        message["From"] = settings.sender_name
    message.set_content(step.get("body") or "")
    raw = base64.urlsafe_b64encode(message.as_bytes()).decode().rstrip("=")
    response = client.post(
        settings.gmail_send_url,
        headers={
            "Authorization": f"Bearer {settings.gmail_access_token}",
            "Content-Type": "application/json",
            "User-Agent": "agenthire",
        },
        json={"raw": raw},
    )
    if response.status_code != 200:
        raise DeliveryError(_gmail_error(response, settings, "the send"), 502)
    body = response.json()
    gmail_id = body.get("id") or ""
    if not gmail_id:
        raise DeliveryError("Gmail did not return a message id. The send was not recorded.", 502)
    return str(gmail_id)


def sync_replies(pipeline: Pipeline, client: httpx.Client | None = None) -> dict:
    """Read Gmail threads for notes this app sent and store any reply snippet."""
    settings = pipeline.settings
    if not settings.gmail_access_token:
        raise DeliveryError(
            "Gmail is not connected. Set GMAIL_ACCESS_TOKEN. Nothing was changed.",
            409,
        )
    sends = pipeline.store.pending_sends()
    owns_client = client is None
    client = client or httpx.Client(timeout=20)
    replies: list[dict] = []
    checked = 0
    seen: set[str] = set()
    try:
        for item in sends:
            candidate_id = item["candidate_id"]
            if candidate_id in seen or item["status"] == "replied":
                continue
            checked += 1
            snippet = reply_snippet(settings, client, item["gmail_id"])
            if not snippet:
                continue
            pipeline.store.record_reply(candidate_id, snippet)
            seen.add(candidate_id)
            replies.append({"candidate_id": candidate_id, "name": item["name"], "note": snippet})
    except httpx.HTTPError as exc:
        raise DeliveryError(
            f"Gmail request failed ({exc.__class__.__name__}). No further replies were recorded.",
            502,
        ) from exc
    finally:
        if owns_client:
            client.close()
    return {"checked": checked, "replies": replies}


def reply_snippet(settings: Settings, client: httpx.Client, gmail_id: str) -> str | None:
    message = _gmail_json(settings, client, f"messages/{gmail_id}", {"format": "minimal"})
    if message is None:
        return None
    thread_id = message.get("threadId") or ""
    if not thread_id:
        return None
    thread = _gmail_json(
        settings,
        client,
        f"threads/{thread_id}",
        {"format": "metadata", "metadataHeaders": "From"},
    )
    if thread is None:
        return None
    for item in thread.get("messages") or []:
        if item.get("id") == gmail_id:
            continue
        labels = set(item.get("labelIds") or [])
        if "SENT" in labels and "INBOX" not in labels:
            continue
        snippet = (item.get("snippet") or "").strip()
        token = settings.gmail_access_token
        if not snippet or (token and token in snippet):
            snippet = "Reply found in the Gmail thread."
        return snippet[:500]
    return None


def _gmail_json(settings: Settings, client: httpx.Client, path: str, params: dict) -> dict | None:
    response = client.get(
        f"{settings.gmail_api.rstrip('/')}/{path}",
        params=params,
        headers={
            "Authorization": f"Bearer {settings.gmail_access_token}",
            "User-Agent": "agenthire",
        },
    )
    if response.status_code == 404:
        return None
    if response.status_code != 200:
        raise DeliveryError(_gmail_error(response, settings, "the mailbox read"), 502)
    body = response.json()
    if not isinstance(body, dict):
        raise DeliveryError("Gmail returned an unexpected mailbox payload.", 502)
    return body


def _gmail_error(response: httpx.Response, settings: Settings, action: str = "the request") -> str:
    message = ""
    try:
        payload = response.json()
        error = payload.get("error") if isinstance(payload, dict) else None
        if isinstance(error, dict):
            message = str(error.get("message") or "")
    except ValueError:
        message = ""
    token = settings.gmail_access_token
    if token and token in message:
        message = ""
    if not message:
        return f"Gmail refused {action} ({response.status_code}). Nothing else was changed."
    return f"Gmail refused {action} ({response.status_code}): {message}"

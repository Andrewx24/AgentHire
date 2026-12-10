"""Connection status for the sources the product knows about."""

from __future__ import annotations

import httpx

from agenthire.config import Settings


def probe_connectors(settings: Settings, client: httpx.Client | None = None) -> list[dict]:
    owns = client is None
    client = client or httpx.Client(timeout=8)
    try:
        github = _github(settings, client)
    finally:
        if owns:
            client.close()
    return [github, _apollo(settings), _gmail(settings)]


def _github(settings: Settings, client: httpx.Client) -> dict:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "agenthire",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if settings.github_token:
        headers["Authorization"] = f"Bearer {settings.github_token}"
    try:
        response = client.get(f"{settings.github_api}/rate_limit", headers=headers)
    except httpx.HTTPError as exc:
        return {
            "id": "github",
            "name": "GitHub",
            "state": "error",
            "detail": f"Could not reach GitHub ({exc.__class__.__name__}).",
        }
    if response.status_code != 200:
        return {
            "id": "github",
            "name": "GitHub",
            "state": "error",
            "detail": f"GitHub status check failed ({response.status_code}).",
        }
    search = (response.json().get("resources") or {}).get("search") or {}
    remaining = search.get("remaining")
    limit = search.get("limit")
    quota = f"Search remaining {remaining}/{limit}." if remaining is not None else "Search is reachable."
    if settings.github_token:
        state = "ready"
        detail = "Token configured. " + quota
    else:
        state = "limited"
        detail = "No GITHUB_TOKEN. Public search is rate limited. " + quota
    if remaining == 0:
        state = "error"
        detail = "GitHub search quota is used up. " + detail
    return {"id": "github", "name": "GitHub", "state": state, "detail": detail}


def _apollo(settings: Settings) -> dict:
    if settings.apollo_api_key:
        return {
            "id": "apollo",
            "name": "Apollo",
            "state": "ready",
            "detail": "API key configured. People search runs when you find candidates.",
        }
    return {
        "id": "apollo",
        "name": "Apollo",
        "state": "off",
        "detail": "Set APOLLO_API_KEY to search Apollo. Finding candidates still runs on GitHub.",
    }


def _gmail(settings: Settings) -> dict:
    if settings.gmail_access_token:
        return {
            "id": "gmail",
            "name": "Gmail",
            "state": "ready",
            "detail": (
                "A Gmail token is set. A send still needs a reviewed draft, a public email, "
                "and your click. Approving a draft does not send it."
            ),
        }
    return {
        "id": "gmail",
        "name": "Gmail",
        "state": "off",
        "detail": (
            "Set GMAIL_ACCESS_TOKEN to send from Gmail. Drafts stay local until then, "
            "and approving a draft does not send it."
        ),
    }

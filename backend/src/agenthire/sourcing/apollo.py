"""Apollo people search. Without an API key the source is skipped, not faked."""

from __future__ import annotations

import re

import httpx

from agenthire.config import Settings
from agenthire.lexicon import find_skills
from agenthire.models import Profile, RoleBrief
from agenthire.sourcing.base import SourceResult

_YEARS_RE = re.compile(r"\b(\d{1,2})\s*\+?\s*(?:years|yrs)\b", re.IGNORECASE)


def normalize_apollo_person(person: dict) -> Profile | None:
    first = (person.get("first_name") or "").strip()
    last = (person.get("last_name") or "").strip()
    name = (person.get("name") or " ".join(part for part in (first, last) if part)).strip()
    if not name:
        name = "Unknown"
    title = (person.get("title") or "").strip()
    organization = person.get("organization") or {}
    company = ""
    if isinstance(organization, dict):
        company = (organization.get("name") or "").strip()
    headline = (person.get("headline") or "").strip()
    location = ", ".join(
        part
        for part in (
            (person.get("city") or "").strip(),
            (person.get("state") or "").strip(),
            (person.get("country") or "").strip(),
        )
        if part
    )
    url = (person.get("linkedin_url") or person.get("twitter_url") or "").strip()
    if url and not url.startswith("http"):
        url = "https://" + url.lstrip("/")
    if not url:
        return None
    email = person.get("email") or None
    if email in {"", "email_not_unlocked"}:
        email = None
    text = " ".join(part for part in (title, company, headline) if part)
    blobs = [part for part in (headline, f"{title} at {company}".strip()) if part and part != "at"]
    year_match = _YEARS_RE.search(headline)
    return Profile(
        source="apollo",
        external_id=str(person.get("id") or url),
        name=name,
        profile_url=url,
        title=title,
        company=company,
        location=location,
        email=email,
        skills=find_skills(text),
        bio=headline,
        evidence_blobs=blobs[:6],
        stated_years=int(year_match.group(1)) if year_match else None,
    )


class ApolloSource:
    name = "apollo"

    def __init__(self, settings: Settings, client: httpx.Client | None = None):
        self.settings = settings
        self._client = client
        self._owns_client = client is None

    def search(self, brief: RoleBrief, limit: int) -> SourceResult:
        if not self.settings.apollo_api_key:
            return SourceResult(
                status="disconnected",
                message="Set APOLLO_API_KEY to search Apollo. This run used the other sources only.",
            )
        client = self._client or httpx.Client(timeout=20)
        payload: dict = {
            "person_titles": brief.title_variants[:5],
            "q_keywords": " ".join(brief.search_keywords[:6]),
            "page": 1,
            "per_page": limit,
        }
        if brief.location and brief.remote_policy != "remote":
            payload["person_locations"] = [brief.location]
        try:
            response = client.post(
                self.settings.apollo_search_url,
                headers={
                    "X-Api-Key": self.settings.apollo_api_key,
                    "Content-Type": "application/json",
                    "User-Agent": "agenthire",
                },
                json=payload,
            )
        except httpx.HTTPError as exc:
            return SourceResult(
                status="error",
                message=f"Apollo request failed ({exc.__class__.__name__}).",
            )
        finally:
            if self._owns_client:
                client.close()
        if response.status_code in {401, 403}:
            return SourceResult(status="error", message="Apollo rejected the API key.")
        if response.status_code != 200:
            return SourceResult(
                status="error",
                message=f"Apollo search failed ({response.status_code}).",
            )
        body = response.json()
        people = body.get("people") or body.get("contacts") or []
        profiles: list[Profile] = []
        for person in people:
            if not isinstance(person, dict):
                continue
            profile = normalize_apollo_person(person)
            if profile is not None:
                profiles.append(profile)
        return SourceResult(
            candidates=profiles,
            status="ok",
            message=f"{len(profiles)} Apollo profiles",
            query=payload["q_keywords"] or None,
        )

"""GitHub user search. Profiles are the API payload, not generated people."""

from __future__ import annotations

import re

import httpx

from agenthire.config import Settings
from agenthire.lexicon import canonical_language, find_skills
from agenthire.models import Profile, RoleBrief
from agenthire.sourcing.base import SourceResult

_TITLE_RE = re.compile(
    r"\b(?:(?:Senior|Staff|Lead|Principal|Junior)\s+)?"
    r"(?:Backend|Frontend|Software|Platform|Data)\s+(?:Engineer|Developer)\b"
)
_YEARS_RE = re.compile(r"\b(\d{1,2})\s*\+?\s*(?:years|yrs)\b", re.IGNORECASE)


def build_queries(brief: RoleBrief) -> list[str]:
    floor = "repos:>5" if brief.seniority in {"senior", "staff", "principal", "lead"} else "repos:>1"
    base = [floor, "type:user"]
    if brief.primary_language:
        base.append(f"language:{brief.primary_language}")
    specific = list(base)
    if brief.location and brief.remote_policy != "remote":
        specific.append(f'location:"{brief.location}"')
    terms = _query_terms(brief)
    if terms:
        specific.append(" ".join(terms[:3]))
    queries = [" ".join(specific)]
    broad = " ".join(base)
    if broad != queries[0]:
        queries.append(broad)
    return queries


def _query_terms(brief: RoleBrief) -> list[str]:
    """Skills the checklist requires, plus a couple of title or domain words.

    OR groups stay out of the query so "FastAPI or Django" does not demand both.
    The local hard filter still accepts either one.
    """
    terms: list[str] = []
    for requirement in brief.skill_requirements("must"):
        if requirement.match_any or not requirement.skills:
            continue
        skill = requirement.skills[0]
        if skill != brief.primary_language and skill not in terms:
            terms.append(skill)
    lowered = {term.lower() for term in terms}
    for keyword in brief.search_keywords:
        if keyword.lower() not in lowered:
            terms.append(keyword)
            lowered.add(keyword.lower())
    return terms


def normalize_github_user(user: dict, repos: list[dict]) -> Profile:
    login = (user.get("login") or "").strip()
    name = (user.get("name") or login or "Unknown").strip()
    bio = (user.get("bio") or "").strip()
    company = (user.get("company") or "").strip().lstrip("@")
    location = (user.get("location") or "").strip()
    email = user.get("email") or None
    blobs: list[str] = []
    skills: list[str] = []
    if bio:
        blobs.append(bio)
        skills.extend(find_skills(bio))
    skills.extend(find_skills(company))
    for repo in repos:
        if not isinstance(repo, dict) or repo.get("fork"):
            continue
        repo_name = repo.get("name") or "repository"
        language = repo.get("language")
        description = (repo.get("description") or "").strip()
        stars = repo.get("stargazers_count") or 0
        if language:
            detail = f": {description}" if description else ""
            blobs.append(f"Repository {repo_name} ({language}, {stars} stars){detail}")
            mapped = canonical_language(language)
            if mapped:
                skills.append(mapped)
        elif description:
            blobs.append(f"Repository {repo_name} ({stars} stars): {description}")
        skills.extend(find_skills(f"{repo_name} {description}"))
    title = ""
    if bio:
        match = _TITLE_RE.search(bio)
        if match:
            title = match.group(0)
    stated_years = None
    year_match = _YEARS_RE.search(bio)
    if year_match:
        stated_years = int(year_match.group(1))
    return Profile(
        source="github",
        external_id=login,
        name=name,
        profile_url=user.get("html_url") or (f"https://github.com/{login}" if login else ""),
        title=title,
        company=company,
        location=location,
        email=email,
        skills=_unique(skills),
        bio=bio,
        evidence_blobs=_unique(blobs)[:8],
        stated_years=stated_years,
    )


class GitHubSource:
    name = "github"

    def __init__(self, settings: Settings, client: httpx.Client | None = None):
        self.settings = settings
        self._client = client
        self._owns_client = client is None

    def search(self, brief: RoleBrief, limit: int) -> SourceResult:
        client = self._client or httpx.Client(timeout=20)
        queries = build_queries(brief)
        try:
            last_error = ""
            for query in queries:
                try:
                    response = client.get(
                        f"{self.settings.github_api}/search/users",
                        params={"q": query, "per_page": limit},
                        headers=self._headers(),
                    )
                except httpx.HTTPError as exc:
                    return SourceResult(
                        status="error",
                        message=f"GitHub request failed ({exc.__class__.__name__}).",
                        query=query,
                    )
                if response.status_code in {403, 429}:
                    return SourceResult(
                        status="error",
                        message=_rate_message(response),
                        query=query,
                    )
                if response.status_code != 200:
                    last_error = f"GitHub search failed ({response.status_code})."
                    continue
                items = response.json().get("items") or []
                if not items:
                    continue
                profiles = self._hydrate(client, items[:limit])
                return SourceResult(
                    candidates=profiles,
                    status="ok",
                    message=f"{len(profiles)} GitHub profiles",
                    query=query,
                )
            if last_error:
                return SourceResult(status="error", message=last_error, query=queries[0])
            return SourceResult(
                status="ok",
                message="GitHub search returned no users.",
                query=queries[-1] if queries else None,
            )
        finally:
            if self._owns_client:
                client.close()

    def _hydrate(self, client: httpx.Client, items: list[dict]) -> list[Profile]:
        profiles: list[Profile] = []
        for item in items:
            login = item.get("login")
            if not login:
                continue
            try:
                user_response = client.get(
                    f"{self.settings.github_api}/users/{login}",
                    headers=self._headers(),
                )
                repo_response = client.get(
                    f"{self.settings.github_api}/users/{login}/repos",
                    params={"per_page": 6, "sort": "updated"},
                    headers=self._headers(),
                )
            except httpx.HTTPError:
                continue
            if user_response.status_code != 200:
                continue
            repos = repo_response.json() if repo_response.status_code == 200 else []
            if not isinstance(repos, list):
                repos = []
            profile = normalize_github_user(user_response.json(), repos)
            if profile.profile_url:
                profiles.append(profile)
        return profiles

    def _headers(self) -> dict[str, str]:
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "agenthire",
        }
        if self.settings.github_token:
            headers["Authorization"] = f"Bearer {self.settings.github_token}"
        return headers


def _rate_message(response: httpx.Response) -> str:
    try:
        message = response.json().get("message") or ""
    except ValueError:
        message = ""
    if "rate limit" in message.lower():
        return "GitHub rate limit reached. Set GITHUB_TOKEN or wait, then search again."
    return message or f"GitHub refused the search ({response.status_code})."


def _unique(items: list[str]) -> list[str]:
    seen: set[str] = set()
    unique: list[str] = []
    for item in items:
        if item and item not in seen:
            seen.add(item)
            unique.append(item)
    return unique

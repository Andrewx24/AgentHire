"""Brief, source, score, and store one shortlist."""

from __future__ import annotations

from agenthire.brief import extract_brief
from agenthire.config import Settings
from agenthire.models import BriefError, Profile, RoleBrief
from agenthire.outreach import draft_sequence
from agenthire.scoring import score_profile
from agenthire.sourcing.apollo import ApolloSource
from agenthire.sourcing.github import GitHubSource
from agenthire.store import Store


class Pipeline:
    def __init__(self, settings: Settings, sources: list | None = None, store: Store | None = None):
        self.settings = settings
        self.store = store or Store(settings.db_path)
        self.sources = (
            sources
            if sources is not None
            else [GitHubSource(settings), ApolloSource(settings)]
        )

    def find(self, job_description: str, limit: int = 8) -> dict:
        limit = max(1, min(int(limit), 15))
        brief = extract_brief(job_description)
        preferences = self.store.preference_context()
        profiles: list[Profile] = []
        sources: list[dict] = []
        for source in self.sources:
            result = source.search(brief, limit)
            profiles.extend(result.candidates)
            sources.append(
                {
                    "name": source.name,
                    "status": result.status,
                    "message": result.message,
                    "query": result.query,
                    "fetched": len(result.candidates),
                }
            )
        profiles = _dedupe(profiles)
        ranked: list[tuple[Profile, object]] = []
        filtered: list[tuple[Profile, object]] = []
        for profile in profiles:
            scored = score_profile(profile, brief, preferences)
            if scored.passed:
                ranked.append((profile, scored))
            else:
                filtered.append((profile, scored))
        ranked.sort(key=lambda item: item[1].score, reverse=True)
        filtered.sort(key=lambda item: item[1].score, reverse=True)
        role_id = self.store.save_run(
            job_description=job_description,
            brief=brief,
            ranked=ranked[:limit],
            filtered=filtered,
            meta={"sources": sources, "preference_note": preferences.note},
        )
        return self.store.get_run(role_id)

    def score_text(self, job_description: str, profile: Profile) -> dict:
        brief = extract_brief(job_description)
        preferences = self.store.preference_context()
        scored = score_profile(profile, brief, preferences)
        return {
            "brief": brief.model_dump(),
            "score": scored.model_dump(),
            "preference_note": preferences.note,
        }

    def refresh(self, role_id: str, limit: int = 8) -> dict:
        """Search the saved job description again and keep people already stored."""
        limit = max(1, min(int(limit), 15))
        run = self.store.get_run(role_id)
        job_description = run["role"]["job_description"]
        brief = extract_brief(job_description)
        preferences = self.store.preference_context()
        profiles: list[Profile] = []
        sources: list[dict] = []
        for source in self.sources:
            result = source.search(brief, limit)
            profiles.extend(result.candidates)
            sources.append(
                {
                    "name": source.name,
                    "status": result.status,
                    "message": result.message,
                    "query": result.query,
                    "fetched": len(result.candidates),
                }
            )
        profiles = _dedupe(profiles)
        known = self.store.known_identities(role_id)
        ranked: list[tuple[Profile, object]] = []
        filtered: list[tuple[Profile, object]] = []
        skipped = 0
        for profile in profiles:
            if (profile.source, profile.external_id.lower()) in known:
                skipped += 1
                continue
            scored = score_profile(profile, brief, preferences)
            if scored.passed:
                ranked.append((profile, scored))
            else:
                filtered.append((profile, scored))
        ranked.sort(key=lambda item: item[1].score, reverse=True)
        filtered.sort(key=lambda item: item[1].score, reverse=True)
        added = self.store.add_candidates(role_id, ranked[:limit], filtered)
        self.store.update_role_brief(
            role_id,
            brief,
            {"sources": sources, "preference_note": preferences.note},
        )
        payload = self.store.get_run(role_id)
        payload["added"] = added
        payload["skipped"] = skipped
        return payload

    def draft_for(self, candidate_id: str) -> dict:
        candidate = self.store.get_candidate(candidate_id)
        run = self.store.get_run(candidate["role_id"])
        brief = RoleBrief.model_validate(run["role"]["brief"])
        profile = Profile(
            source=candidate["source"],
            external_id=candidate["external_id"],
            name=candidate["name"],
            profile_url=candidate["profile_url"],
            title=candidate["title"],
            company=candidate["company"],
            location=candidate["location"],
            email=candidate["email"],
            skills=candidate["skills"],
            bio=candidate["bio"],
            evidence_blobs=candidate["evidence"],
        )
        sequence = draft_sequence(
            profile,
            brief,
            self.settings,
            company=run["role"]["company"],
        )
        return self.store.save_outreach(candidate_id, sequence)


def _dedupe(profiles: list[Profile]) -> list[Profile]:
    seen_urls: set[str] = set()
    seen_ids: set[tuple[str, str]] = set()
    unique: list[Profile] = []
    for profile in profiles:
        url = profile.profile_url.strip().rstrip("/").lower()
        identity = (profile.source, profile.external_id.lower())
        if not url or url in seen_urls or identity in seen_ids:
            continue
        seen_urls.add(url)
        seen_ids.add(identity)
        unique.append(profile)
    return unique


__all__ = ["Pipeline", "BriefError"]

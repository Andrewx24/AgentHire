"""Multi-stage score against a structured brief.

Hard filters use only requirements the source can actually show. Years that
are not written on the profile stay missing; they do not delete the person.
Account age is never treated as years of experience.
"""

from __future__ import annotations

import re

from pydantic import BaseModel, Field

from agenthire.lexicon import find_skills, skill_in_text
from agenthire.models import Profile, Requirement, RoleBrief, Score

WEIGHTS = {
    "skill": 0.40,
    "experience": 0.20,
    "evidence": 0.25,
    "domain": 0.10,
    "soft": 0.05,
}

_OWNERSHIP_WORDS = ("maintainer", "founder", "founded", "led ", "open source", "open-source")
# "machine learning" and "deep learning" are skills, not a seniority signal.
_BEGINNER_MARKERS = (
    "learning python",
    "learning to ",
    "still learning",
    "future developer",
    "beginner",
    "bootcamp",
    "aspiring developer",
    "aspiring engineer",
)
_SENIOR_BAR = {"senior", "staff", "principal", "lead"}

_LOCATION_GROUPS = (
    ("new york", "nyc", "ny"),
    ("san francisco", "sf", "bay area"),
    ("los angeles", "la"),
)


class PreferenceContext(BaseModel):
    note: str = ""
    good_skills: list[str] = Field(default_factory=list)


def score_profile(
    profile: Profile,
    brief: RoleBrief,
    preferences: PreferenceContext | None = None,
) -> Score:
    preferences = preferences or PreferenceContext()
    met: list[str] = []
    missing: list[str] = []
    reasons: list[str] = []

    for skill in brief.excluded_skills:
        if _has_skill(profile, skill):
            reasons.append(f"Deal-breaker: profile lists {skill}")

    met_skills: list[str] = []
    must_skills = brief.skill_requirements("must")
    for requirement in must_skills:
        if _requirement_met(profile, requirement):
            met.append(requirement.label)
            met_skills.extend(requirement.skills if requirement.match_any else requirement.skills)
        else:
            reasons.append(f"Missing must-have: {requirement.label}")
            missing.append(requirement.label)

    for requirement in brief.skill_requirements("nice"):
        if _requirement_met(profile, requirement):
            met.append(requirement.label)
            met_skills.extend(requirement.skills)
        else:
            missing.append(requirement.label)

    experience = _experience(profile, brief, met, missing, reasons)
    seniority_note = ""
    if _early_for_senior_role(profile, brief):
        experience = min(experience, 30)
        seniority_note = f"The profile reads as early-career for a {brief.seniority} role."
    if brief.remote_policy in {"onsite", "hybrid"} and brief.location:
        _location(profile, brief, missing, reasons)

    text = profile.searchable_text()
    domain_score = _domain(brief, text, met, missing)
    quotes = _quotes(profile, _unique(met_skills))
    stuffed = _keyword_stuffed(profile)
    evidence_score = _evidence_score(quotes, stuffed, profile)
    soft = _soft(text)
    skill_score = _skill_score(brief, must_skills, met)

    stages = {
        "skill": skill_score,
        "experience": experience,
        "evidence": evidence_score,
        "domain": domain_score,
        "soft": soft,
    }
    base = round(sum(WEIGHTS[name] * stages[name] for name in WEIGHTS))
    bump = _preference_bump(profile, brief, preferences)
    final = max(0, min(100, base + bump))

    why = _why(met, missing, quotes, stuffed, bump, preferences, seniority_note)
    return Score(
        passed=not reasons,
        score=final,
        must_haves_met=_unique(met),
        missing=_unique(missing),
        evidence=quotes,
        why_match=why,
        stages=stages,
        filter_reasons=reasons,
    )


def _requirement_met(profile: Profile, requirement: Requirement) -> bool:
    checks = [_has_skill(profile, skill) for skill in requirement.skills]
    if not checks:
        return False
    return any(checks) if requirement.match_any else all(checks)


def _has_skill(profile: Profile, skill: str) -> bool:
    if skill in profile.skills:
        return True
    return skill_in_text(profile.searchable_text(), skill)


def _experience(
    profile: Profile,
    brief: RoleBrief,
    met: list[str],
    missing: list[str],
    reasons: list[str],
) -> int:
    if brief.years_required is None:
        return 75
    if profile.stated_years is None:
        missing.append(f"{brief.years_required}+ years (not shown on the profile)")
        return 40
    if profile.stated_years < brief.years_required:
        reasons.append(
            f"Stated experience is {profile.stated_years} years; the role asks for "
            f"{brief.years_required}+"
        )
        return 10
    met.append(f"{profile.stated_years}+ years stated")
    return 100


def _location(profile: Profile, brief: RoleBrief, missing: list[str], reasons: list[str]) -> None:
    if not profile.location:
        if brief.remote_policy == "onsite":
            missing.append(f"Location is not on the profile (onsite role in {brief.location})")
        return
    if _locations_conflict(brief.location, profile.location):
        reasons.append(
            f"Location {profile.location} does not match {brief.remote_policy} role in {brief.location}"
        )


def _locations_conflict(required: str, actual: str) -> bool:
    req = required.lower()
    act = actual.lower()
    if req in act or act in req:
        return False
    for group in _LOCATION_GROUPS:
        if _in_group(req, group) and _in_group(act, group):
            return False
    return True


def _in_group(place: str, group: tuple[str, ...]) -> bool:
    return any(_contains_token(place, token) for token in group)


def _contains_token(place: str, token: str) -> bool:
    return re.search(rf"(?<![a-z]){re.escape(token)}(?![a-z])", place) is not None


def _domain(brief: RoleBrief, text: str, met: list[str], missing: list[str]) -> int:
    if not brief.domains:
        return 70
    lowered = text.lower()
    hits = [domain for domain in brief.domains if domain.lower() in lowered]
    for domain in brief.domains:
        if domain in hits:
            met.append(domain)
        else:
            missing.append(domain)
    if not hits:
        return 20
    return round(100 * len(hits) / len(brief.domains))


def _quotes(profile: Profile, skills: list[str]) -> list[str]:
    if not skills:
        return []
    picked: list[str] = []
    for blob in profile.evidence_blobs:
        if any(skill_in_text(blob, skill) for skill in skills):
            cleaned = blob.strip()
            if cleaned and cleaned not in picked:
                picked.append(cleaned)
    if len(picked) < 2 and profile.bio and any(skill_in_text(profile.bio, skill) for skill in skills):
        snippet = profile.bio.strip()[:240]
        if snippet and snippet not in picked:
            picked.append(snippet)
    return picked[:4]


def _keyword_stuffed(profile: Profile) -> bool:
    bio = profile.bio or ""
    if bio.count(",") < 12 or len(find_skills(bio)) < 12:
        return False
    repo_blobs = [blob for blob in profile.evidence_blobs if blob.strip() != bio.strip() and "Repository" in blob]
    return len(repo_blobs) <= 1


def _evidence_score(quotes: list[str], stuffed: bool, profile: Profile) -> int:
    if not quotes:
        score = 30
    else:
        stars = [value for quote in quotes if (value := _repo_stars(quote)) is not None]
        score = 35
        if any(value >= 20 for value in stars):
            score += 35
        elif any(value >= 5 and not _badge_repo(quote) for quote, value in _starred(quotes)):
            score += 20
        elif any(value >= 1 for value in stars):
            score += 10
        if any(not quote.startswith("Repository ") for quote in quotes):
            score += 10
        weak_repos = [quote for quote in quotes if quote.startswith("Repository ")]
        if weak_repos and all(_repo_stars(quote) in {0, None} or _badge_repo(quote) for quote in weak_repos):
            score = min(score, 45)
        if _beginner(profile) and not any(value >= 5 and not _badge_repo(quote) for quote, value in _starred(quotes)):
            score = min(score, 40)
    if stuffed:
        return min(score, 35)
    return min(100, score)


def _starred(quotes: list[str]) -> list[tuple[str, int]]:
    pairs = []
    for quote in quotes:
        stars = _repo_stars(quote)
        if stars is not None:
            pairs.append((quote, stars))
    return pairs


def _repo_stars(quote: str) -> int | None:
    if not quote.startswith("Repository "):
        return None
    match = re.search(r"(\d+)\s+stars", quote)
    return int(match.group(1)) if match else None


def _badge_repo(quote: str) -> bool:
    return quote.startswith("Repository ") and "badge" in quote.lower()


def _beginner(profile: Profile) -> bool:
    lowered = profile.searchable_text().lower()
    return any(marker in lowered for marker in _BEGINNER_MARKERS)


def _early_for_senior_role(profile: Profile, brief: RoleBrief) -> bool:
    if brief.seniority not in _SENIOR_BAR or not _beginner(profile):
        return False
    lowered = profile.searchable_text().lower()
    return not any(token in lowered for token in ("senior ", "staff engineer", "principal ", "tech lead"))


def _soft(text: str) -> int:
    lowered = text.lower()
    score = 50
    for word in _OWNERSHIP_WORDS:
        if word in lowered:
            score += 10
    return min(100, score)


def _skill_score(brief: RoleBrief, must_skills: list[Requirement], met: list[str]) -> int:
    met_labels = set(met)
    if not must_skills:
        base = 60
    else:
        hit = sum(1 for requirement in must_skills if requirement.label in met_labels)
        base_ratio = hit / len(must_skills)
        nice = brief.skill_requirements("nice")
        if not nice:
            return round(100 * base_ratio)
        nice_hit = sum(1 for requirement in nice if requirement.label in met_labels)
        return round(70 * base_ratio + 30 * (nice_hit / len(nice)))
    return base


def _preference_bump(profile: Profile, brief: RoleBrief, preferences: PreferenceContext) -> int:
    if not preferences.good_skills:
        return 0
    must = set()
    for requirement in brief.skill_requirements("must"):
        must.update(requirement.skills)
    good = set(preferences.good_skills)
    extra = [skill for skill in profile.skills if skill in good and skill not in must]
    return min(8, 4 * len(extra))


def _why(
    met: list[str],
    missing: list[str],
    quotes: list[str],
    stuffed: bool,
    bump: int,
    preferences: PreferenceContext,
    seniority_note: str = "",
) -> str:
    parts: list[str] = []
    if met:
        parts.append("Matches " + ", ".join(_unique(met)[:5]) + ".")
    if missing:
        parts.append("Not shown: " + ", ".join(_unique(missing)[:4]) + ".")
    if quotes:
        parts.append("Evidence is quoted from the profile.")
    else:
        parts.append("No profile text quoted the matched skills.")
    if stuffed:
        parts.append("The bio reads as a keyword list, so evidence was discounted.")
    if seniority_note:
        parts.append(seniority_note)
    if bump and preferences.note:
        parts.append(preferences.note)
    elif bump:
        parts.append("Recent good-fit decisions raised this slightly.")
    return " ".join(parts)


def _unique(items: list[str]) -> list[str]:
    seen: set[str] = set()
    unique: list[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            unique.append(item)
    return unique

"""Shared records for briefs, profiles, and scores."""

from __future__ import annotations

from pydantic import BaseModel, Field


class Requirement(BaseModel):
    label: str
    kind: str  # skill, years, domain, other
    skills: list[str] = Field(default_factory=list)
    match_any: bool = False
    years: int | None = None
    section: str  # must, nice, deal


class RoleBrief(BaseModel):
    title: str
    company: str = ""
    must_haves: list[Requirement] = Field(default_factory=list)
    nice_to_haves: list[Requirement] = Field(default_factory=list)
    deal_breakers: list[str] = Field(default_factory=list)
    excluded_skills: list[str] = Field(default_factory=list)
    years_required: int | None = None
    location: str = ""
    remote_policy: str = "unspecified"
    title_variants: list[str] = Field(default_factory=list)
    search_keywords: list[str] = Field(default_factory=list)
    primary_language: str | None = None
    seniority: str | None = None
    domains: list[str] = Field(default_factory=list)
    compliance_warnings: list[str] = Field(default_factory=list)

    def skill_requirements(self, section: str) -> list[Requirement]:
        pool = self.must_haves if section == "must" else self.nice_to_haves
        return [item for item in pool if item.kind == "skill"]


class Profile(BaseModel):
    source: str
    external_id: str
    name: str
    profile_url: str
    title: str = ""
    company: str = ""
    location: str = ""
    email: str | None = None
    skills: list[str] = Field(default_factory=list)
    bio: str = ""
    evidence_blobs: list[str] = Field(default_factory=list)
    stated_years: int | None = None

    def searchable_text(self) -> str:
        parts = [self.bio, self.title, self.company, self.location, " ".join(self.skills)]
        parts.extend(self.evidence_blobs)
        return "\n".join(part for part in parts if part)


class Score(BaseModel):
    passed: bool
    score: int
    must_haves_met: list[str] = Field(default_factory=list)
    missing: list[str] = Field(default_factory=list)
    evidence: list[str] = Field(default_factory=list)
    why_match: str = ""
    stages: dict[str, int] = Field(default_factory=dict)
    filter_reasons: list[str] = Field(default_factory=list)


class SourceHit(BaseModel):
    name: str
    status: str
    message: str
    query: str | None = None
    fetched: int = 0


class BriefError(ValueError):
    """The job description cannot be searched without guessing."""

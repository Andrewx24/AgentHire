"""Turn a job description into a structured checklist and search brief."""

from __future__ import annotations

import re

from agenthire.compliance import compliance_warnings, line_is_protected
from agenthire.lexicon import GITHUB_LANGUAGES, find_domains, find_skills
from agenthire.models import BriefError, Requirement, RoleBrief

_HEADER_MAP = {
    "requirements": "must",
    "requirement": "must",
    "must haves": "must",
    "must have": "must",
    "what youll need": "must",
    "qualifications": "must",
    "qualification": "must",
    "nice to have": "nice",
    "nice to haves": "nice",
    "preferred": "nice",
    "preferred qualifications": "nice",
    "bonus": "nice",
    "bonuses": "nice",
    "deal breakers": "deal",
    "deal breaker": "deal",
    "dealbreakers": "deal",
}

_TITLE_RE = re.compile(
    r"\b(?:(?:Senior|Staff|Lead|Principal|Junior|Founding)\s+)?"
    r"(?:(?:Backend|Frontend|Full[- ]Stack|Software|Platform|Data|ML|DevOps|"
    r"Security|Infrastructure|Mobile|Machine Learning)\s+)+"
    r"(?:Engineer|Developer)\b",
    re.IGNORECASE,
)
_YEARS_RE = re.compile(r"\b(\d{1,2})\s*\+?\s*(?:years|yrs)\b", re.IGNORECASE)
_BULLET_RE = re.compile(r"^(?:[-*•]|\d+[.)])\s+(.*)$")
_COMPANY_RE = re.compile(r"^company\s*:\s*(.+)$", re.IGNORECASE | re.MULTILINE)
_LOCATION_RE = re.compile(
    r"^(?:location|based in|office)\s*:\s*(.+)$",
    re.IGNORECASE | re.MULTILINE,
)
_NEG_RE = re.compile(r"\b(?:no|not|without|excluding)\b", re.IGNORECASE)

_CITIES: list[tuple[str, str]] = [
    ("san francisco", "San Francisco"),
    ("new york", "New York"),
    ("los angeles", "Los Angeles"),
    ("bay area", "San Francisco"),
    ("nyc", "New York"),
    ("london", "London"),
    ("austin", "Austin"),
    ("seattle", "Seattle"),
    ("boston", "Boston"),
    ("chicago", "Chicago"),
    ("denver", "Denver"),
    ("toronto", "Toronto"),
    ("berlin", "Berlin"),
]

_TITLE_STOP = {
    "senior",
    "staff",
    "lead",
    "principal",
    "junior",
    "founding",
    "engineer",
    "developer",
    "software",
    "backend",
    "frontend",
    "platform",
    "mobile",
    "data",
    "fullstack",
    "full-stack",
    "and",
    "the",
    "for",
    "with",
    "open",
    "role",
}


def extract_brief(job_description: str) -> RoleBrief:
    text = (job_description or "").replace("\r\n", "\n").strip()
    if len(text) < 10:
        raise BriefError("Paste a job description before searching.")

    warnings = compliance_warnings(text)
    buckets = _split_sections(text)
    company = _company(text)
    title = _title(text, buckets)
    location = _location(text)
    policy = _remote_policy(text)

    must_items = _clean_items(buckets["must"], warnings)
    nice_items = _clean_items(buckets["nice"], warnings)
    deal_items = _clean_items(buckets["deal"], warnings)
    if not must_items:
        must_items = [
            item
            for item in _clean_items(buckets["intro"], warnings)
            if find_skills(item) or _YEARS_RE.search(item)
        ]

    must_haves, years_values, excluded = _requirements(must_items, "must")
    nice_haves, _, excluded_nice = _requirements(nice_items, "nice")
    excluded.extend(excluded_nice)
    deal_breakers, excluded_deals = _deal_breakers(deal_items)
    excluded.extend(excluded_deals)

    years_required = max(years_values) if years_values else None
    if years_required is not None:
        must_haves.insert(
            0,
            Requirement(
                label=f"{years_required}+ years",
                kind="years",
                years=years_required,
                section="must",
            ),
        )

    domains = _unique(find_domains(text))
    for domain in domains:
        target = nice_haves
        # A domain written inside a must-have line stays on the must checklist,
        # but it is not a hard filter: most public profiles never name an industry.
        if any(domain in item.lower() for item in must_items):
            target = must_haves
        if not any(req.label == domain for req in target):
            target.append(
                Requirement(label=domain, kind="domain", section="must" if target is must_haves else "nice")
            )

    skill_pool = [req for req in must_haves if req.kind == "skill"]
    if not skill_pool:
        raise BriefError(
            "The description needs at least one concrete skill "
            "(for example Python or React) so the search does not guess."
        )

    primary = _primary_language(skill_pool)
    variants = _title_variants(title)
    keywords = _keywords(title, domains)

    return RoleBrief(
        title=title,
        company=company,
        must_haves=must_haves,
        nice_to_haves=nice_haves,
        deal_breakers=deal_breakers,
        excluded_skills=_unique(excluded),
        years_required=years_required,
        location=location,
        remote_policy=policy,
        title_variants=variants,
        search_keywords=keywords,
        primary_language=primary,
        seniority=_seniority(title),
        domains=domains,
        compliance_warnings=warnings,
    )


def _split_sections(text: str) -> dict[str, list[str]]:
    current = "intro"
    buckets: dict[str, list[str]] = {"intro": [], "must": [], "nice": [], "deal": []}
    for line in text.splitlines():
        key = _header_key(line)
        if key in _HEADER_MAP:
            current = _HEADER_MAP[key]
            continue
        buckets[current].append(line)
    return buckets


def _header_key(line: str) -> str:
    stripped = re.sub(r"^[\s\-*•\d.)]+", "", line).strip().rstrip(":").strip().lower()
    stripped = stripped.replace("’", "'").replace("'", "")
    stripped = stripped.replace("-", " ")
    return re.sub(r"\s+", " ", stripped).strip()


def _clean_items(lines: list[str], warnings: list[str]) -> list[str]:
    items: list[str] = []
    for line in lines:
        stripped = line.strip()
        if not stripped or _header_key(stripped) in _HEADER_MAP:
            continue
        if re.match(r"^(?:company|location|based in|office)\s*:", stripped, re.IGNORECASE):
            continue
        match = _BULLET_RE.match(stripped)
        text = (match.group(1) if match else stripped).strip()
        if not text or len(text) > 400:
            continue
        if line_is_protected(text):
            warning = "Ignored a line that filters on a protected characteristic: " + text
            if warning not in warnings:
                warnings.append(warning)
            continue
        items.append(text)
    return items


def _requirements(
    items: list[str], section: str
) -> tuple[list[Requirement], list[int], list[str]]:
    requirements: list[Requirement] = []
    years: list[int] = []
    excluded: list[str] = []
    for item in items:
        year_match = _YEARS_RE.search(item)
        if year_match and section == "must":
            years.append(int(year_match.group(1)))
        if _NEG_RE.search(item):
            negated = find_skills(item)
            if negated:
                excluded.extend(negated)
                continue
        alternatives = _alternatives(item)
        if alternatives:
            requirements.append(
                Requirement(
                    label=" or ".join(alternatives),
                    kind="skill",
                    skills=alternatives,
                    match_any=True,
                    section=section,
                )
            )
            continue
        skills = find_skills(item)
        if skills:
            for skill in skills:
                requirements.append(
                    Requirement(label=skill, kind="skill", skills=[skill], section=section)
                )
            continue
        if section == "must" and not year_match:
            requirements.append(Requirement(label=item, kind="other", section=section))
    return _dedupe_requirements(requirements), years, excluded


def _alternatives(item: str) -> list[str] | None:
    if not re.search(r"\bor\b|/", item, re.IGNORECASE):
        return None
    parts = re.split(r"\bor\b|/", item, flags=re.IGNORECASE)
    skills: list[str] = []
    for part in parts:
        for skill in find_skills(part):
            if skill not in skills:
                skills.append(skill)
    if len(skills) >= 2:
        return skills
    return None


def _deal_breakers(items: list[str]) -> tuple[list[str], list[str]]:
    notes: list[str] = []
    excluded: list[str] = []
    for item in items:
        skills = find_skills(item)
        if skills and _NEG_RE.search(item):
            excluded.extend(skills)
            continue
        notes.append(item)
    return notes, excluded


def _dedupe_requirements(items: list[Requirement]) -> list[Requirement]:
    seen: set[tuple] = set()
    unique: list[Requirement] = []
    for item in items:
        key = (item.kind, item.label, tuple(item.skills), item.match_any)
        if key in seen:
            continue
        seen.add(key)
        unique.append(item)
    return unique


def _company(text: str) -> str:
    match = _COMPANY_RE.search(text)
    return match.group(1).strip() if match else ""


def _title(text: str, buckets: dict[str, list[str]]) -> str:
    titled = re.search(r"^title\s*:\s*(.+)$", text, re.IGNORECASE | re.MULTILINE)
    if titled:
        return titled.group(1).strip()
    match = _TITLE_RE.search(text)
    if match:
        return _clean_title(match.group(0))
    for line in buckets["intro"]:
        stripped = line.strip()
        if stripped and len(stripped) <= 80 and not stripped.endswith(":"):
            return stripped
    return "Open role"


def _clean_title(title: str) -> str:
    return re.sub(r"\s+", " ", title).strip()


def _location(text: str) -> str:
    match = _LOCATION_RE.search(text)
    raw = match.group(1).strip() if match else text
    lowered = raw.lower()
    for needle, canonical in _CITIES:
        if re.search(rf"(?<![a-z]){re.escape(needle)}(?![a-z])", lowered):
            return canonical
    if match:
        # Keep a short explicit location even if it is not in the city list.
        token = re.split(r"[,(]", raw, maxsplit=1)[0].strip()
        if token and token.lower() not in {"remote", "hybrid", "onsite", "on-site"}:
            return token[:80]
    return ""


def _remote_policy(text: str) -> str:
    lowered = text.lower()
    hybrid = "hybrid" in lowered or "days in office" in lowered or "days/week" in lowered
    onsite = any(token in lowered for token in ("on-site", "onsite", "in office", "in-office"))
    remote = re.search(r"\bremote\b", lowered) is not None
    if hybrid or (onsite and remote):
        return "hybrid"
    if onsite:
        return "onsite"
    if remote:
        return "remote"
    return "unspecified"


def _seniority(title: str) -> str | None:
    match = re.search(r"\b(senior|staff|principal|lead)\b", title, re.IGNORECASE)
    return match.group(1).lower() if match else None


def _primary_language(requirements: list[Requirement]) -> str | None:
    for requirement in requirements:
        for skill in requirement.skills:
            if skill in GITHUB_LANGUAGES:
                return skill
    return None


def _title_variants(title: str) -> list[str]:
    variants = [title]
    if re.search(r"\bengineer\b", title, re.IGNORECASE):
        variants.append(re.sub(r"\bengineer\b", "Developer", title, flags=re.IGNORECASE))
    elif re.search(r"\bdeveloper\b", title, re.IGNORECASE):
        variants.append(re.sub(r"\bdeveloper\b", "Engineer", title, flags=re.IGNORECASE))
    stripped = re.sub(
        r"^(?:Senior|Staff|Lead|Principal|Junior|Founding)\s+",
        "",
        title,
        flags=re.IGNORECASE,
    ).strip()
    if stripped and stripped.lower() != title.lower():
        variants.append(stripped)
    return _unique(variants)


def _keywords(title: str, domains: list[str]) -> list[str]:
    words: list[str] = []
    words.extend(domains[:2])
    for token in re.findall(r"[A-Za-z][A-Za-z+.#-]{2,}", title):
        lowered = token.lower()
        if lowered not in _TITLE_STOP and lowered not in words:
            words.append(lowered)
    return words[:4]


def _unique(items: list[str]) -> list[str]:
    seen: set[str] = set()
    unique: list[str] = []
    for item in items:
        if item and item not in seen:
            seen.add(item)
            unique.append(item)
    return unique

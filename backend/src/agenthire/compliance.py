"""Strip protected characteristics out of recruiting decisions.

Years of experience, skills, location, and work authorization can be job
requirements. Age, sex, race, religion, and similar traits cannot.
"""

from __future__ import annotations

import re

# Phrases that are hiring filters, not incidental words. "Black-box testing"
# and the verb "go" must not match.
_BIAS_LINE = re.compile(
    r"("
    r"\b(?:must be|should be|only|prefer(?:red)?)\s+(?:a |an )?"
    r"(?:white|black|asian|hispanic|latino|latina|gay|straight|christian|muslim|"
    r"jewish|hindu|buddhist|young|male|female|man|woman)\b"
    r"|"
    r"\b(?:males?|females?|men|women) only\b"
    r"|"
    r"\bmust be a (?:man|woman|male|female)\b"
    r"|"
    r"\b(?:under|over|age)\s+\d{2}\b"
    r"|"
    r"\bdigital native\b"
    r"|"
    r"\byoung (?:team|professional|gun)s?\b"
    r")",
    re.IGNORECASE,
)


def line_is_protected(text: str) -> bool:
    return _BIAS_LINE.search(text) is not None


def compliance_warnings(text: str) -> list[str]:
    warnings: list[str] = []
    for raw in text.splitlines():
        line = raw.strip()
        if line and line_is_protected(line):
            warnings.append(
                "Ignored a line that filters on a protected characteristic: "
                + _short(line)
            )
    # De-duplicate while keeping order.
    seen: set[str] = set()
    unique: list[str] = []
    for warning in warnings:
        if warning not in seen:
            seen.add(warning)
            unique.append(warning)
    return unique


def _short(text: str, limit: int = 140) -> str:
    cleaned = " ".join(text.split())
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[: limit - 1].rstrip() + "…"

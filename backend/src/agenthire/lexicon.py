"""Skill and domain vocabulary used by intake and scoring.

Matching is lexical on purpose: a hit has to appear in the job text or in
source profile text. Nothing here infers a skill that was not written down.
"""

from __future__ import annotations

import re

# Longer aliases are checked first so "postgresql" wins over shorter tokens
# and "javascript" is not also reported as "java".
ALIASES: list[tuple[str, str]] = [
    ("typescript", "TypeScript"),
    ("javascript", "JavaScript"),
    ("postgresql", "PostgreSQL"),
    ("kubernetes", "Kubernetes"),
    ("tensorflow", "TensorFlow"),
    ("pytorch", "PyTorch"),
    ("postgres", "PostgreSQL"),
    ("next.js", "Next.js"),
    ("nextjs", "Next.js"),
    ("node.js", "Node.js"),
    ("nodejs", "Node.js"),
    ("react native", "React Native"),
    ("fastapi", "FastAPI"),
    ("django", "Django"),
    ("flask", "Flask"),
    ("spring boot", "Spring"),
    ("spring", "Spring"),
    ("rails", "Ruby on Rails"),
    ("ruby on rails", "Ruby on Rails"),
    ("graphql", "GraphQL"),
    ("docker", "Docker"),
    ("terraform", "Terraform"),
    ("ansible", "Ansible"),
    ("kafka", "Kafka"),
    ("redis", "Redis"),
    ("mongodb", "MongoDB"),
    ("mysql", "MySQL"),
    ("sqlite", "SQLite"),
    ("aws", "AWS"),
    ("gcp", "GCP"),
    ("azure", "Azure"),
    ("python", "Python"),
    ("react", "React"),
    ("vue", "Vue"),
    ("angular", "Angular"),
    ("svelte", "Svelte"),
    ("golang", "Go"),
    ("rust", "Rust"),
    ("java", "Java"),
    ("kotlin", "Kotlin"),
    ("swift", "Swift"),
    ("scala", "Scala"),
    ("elixir", "Elixir"),
    ("haskell", "Haskell"),
    ("ruby", "Ruby"),
    ("php", "PHP"),
    ("c#", "C#"),
    ("c++", "C++"),
    ("dart", "Dart"),
    ("html", "HTML"),
    ("css", "CSS"),
    ("sql", "SQL"),
    ("spark", "Spark"),
    ("airflow", "Airflow"),
    ("dbt", "dbt"),
    ("snowflake", "Snowflake"),
    ("bigquery", "BigQuery"),
    ("linux", "Linux"),
    ("git", "Git"),
    ("ci/cd", "CI/CD"),
    ("llm", "LLMs"),
    ("llms", "LLMs"),
    ("openai", "OpenAI"),
    ("langchain", "LangChain"),
]

# Case-sensitive on purpose. A lowercase "go" is the verb.
CASE_SENSITIVE: list[tuple[str, str]] = [
    ("Go", "Go"),
]

GITHUB_LANGUAGES = {
    "Python",
    "TypeScript",
    "JavaScript",
    "Go",
    "Rust",
    "Java",
    "Ruby",
    "PHP",
    "Swift",
    "Kotlin",
    "Scala",
    "C#",
    "C++",
    "Dart",
    "Elixir",
}

GITHUB_LANGUAGE_NAMES = {
    "Python": "Python",
    "TypeScript": "TypeScript",
    "JavaScript": "JavaScript",
    "Go": "Go",
    "Rust": "Rust",
    "Java": "Java",
    "Ruby": "Ruby",
    "PHP": "PHP",
    "Swift": "Swift",
    "Kotlin": "Kotlin",
    "Scala": "Scala",
    "C#": "C#",
    "C++": "C++",
    "Dart": "Dart",
    "Elixir": "Elixir",
}

DOMAINS: list[tuple[str, str]] = [
    ("machine learning", "machine learning"),
    ("health tech", "healthcare"),
    ("healthcare", "healthcare"),
    ("developer tools", "devtools"),
    ("devtools", "devtools"),
    ("infrastructure", "infrastructure"),
    ("e-commerce", "e-commerce"),
    ("ecommerce", "e-commerce"),
    ("fintech", "fintech"),
    ("lending", "lending"),
    ("payments", "payments"),
    ("billing", "billing"),
    ("security", "security"),
    ("climate", "climate"),
]


def _boundary(alias: str, *, ignore_case: bool) -> re.Pattern[str]:
    flags = re.IGNORECASE if ignore_case else 0
    return re.compile(
        rf"(?<![A-Za-z0-9]){re.escape(alias)}(?![A-Za-z0-9])",
        flags,
    )


_ALIAS_PATTERNS = [
    (_boundary(alias, ignore_case=True), canonical)
    for alias, canonical in sorted(ALIASES, key=lambda item: len(item[0]), reverse=True)
]
_CASE_PATTERNS = [(_boundary(alias, ignore_case=False), canonical) for alias, canonical in CASE_SENSITIVE]
_DOMAIN_PATTERNS = [
    (_boundary(alias, ignore_case=True), canonical)
    for alias, canonical in sorted(DOMAINS, key=lambda item: len(item[0]), reverse=True)
]


def find_skills(text: str) -> list[str]:
    if not text:
        return []
    found: list[str] = []
    seen: set[str] = set()

    def add(canonical: str) -> None:
        if canonical not in seen:
            seen.add(canonical)
            found.append(canonical)

    for pattern, canonical in _ALIAS_PATTERNS:
        if pattern.search(text):
            add(canonical)
    for pattern, canonical in _CASE_PATTERNS:
        if pattern.search(text):
            add(canonical)
    return found


def find_domains(text: str) -> list[str]:
    if not text:
        return []
    found: list[str] = []
    seen: set[str] = set()
    for pattern, canonical in _DOMAIN_PATTERNS:
        if pattern.search(text) and canonical not in seen:
            seen.add(canonical)
            found.append(canonical)
    return found


def canonical_language(language: str | None) -> str | None:
    if not language:
        return None
    return GITHUB_LANGUAGE_NAMES.get(language)


def skill_in_text(text: str, skill: str) -> bool:
    return skill in find_skills(text)

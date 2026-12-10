"""Runtime settings. Secrets come from the environment, never from source."""

from __future__ import annotations

import os
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


def repo_root() -> Path:
    # backend/src/agenthire/config.py -> repository root
    return Path(__file__).resolve().parents[3]


def load_repo_env() -> None:
    """Load the repo .env without overriding variables already set in the shell."""
    for path in (repo_root() / ".env", Path.cwd() / ".env"):
        if not path.is_file():
            continue
        for raw in path.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")

    github_token: str = ""
    apollo_api_key: str = ""
    agenthire_db: str = ""
    sender_name: str = ""
    sender_company: str = ""
    physical_address: str = ""
    gmail_access_token: str = ""
    github_api: str = "https://api.github.com"
    apollo_search_url: str = "https://api.apollo.io/api/v1/mixed_people/search"
    gmail_api: str = "https://gmail.googleapis.com/gmail/v1/users/me"
    gmail_send_url: str = "https://gmail.googleapis.com/gmail/v1/users/me/messages/send"

    @property
    def db_path(self) -> Path:
        if self.agenthire_db:
            return Path(self.agenthire_db)
        return repo_root() / "data" / "agenthire.sqlite"

    @property
    def data_dir(self) -> Path:
        return self.db_path.parent

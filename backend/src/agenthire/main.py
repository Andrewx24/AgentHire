"""FastAPI entrypoint."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from agenthire import __version__
from agenthire.api import register
from agenthire.config import Settings, load_repo_env
from agenthire.connectors import probe_connectors
from agenthire.pipeline import Pipeline

_LOCAL_ORIGINS = [
    "http://localhost:3000",
    "http://127.0.0.1:3000",
]


def create_app(pipeline: Pipeline | None = None, connector_probe=None) -> FastAPI:
    load_repo_env()
    settings = pipeline.settings if pipeline is not None else Settings()
    pipeline = pipeline or Pipeline(settings)
    app = FastAPI(title="AgentHire", version=__version__)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=_LOCAL_ORIGINS,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.state.pipeline = pipeline
    app.state.connector_probe = connector_probe or (lambda: probe_connectors(settings))
    register(app)
    return app


app = create_app()

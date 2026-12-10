"""Local commands for a job description file or stdin."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Annotated, Optional

import typer

from agenthire.config import Settings, load_repo_env
from agenthire.models import BriefError
from agenthire.pipeline import Pipeline

app = typer.Typer(add_completion=False, help="Find and score candidates from a job description.")


@app.command()
def find(
    jd: Annotated[
        Optional[Path],
        typer.Option("--jd", help="Text file with the job description. Otherwise read stdin."),
    ] = None,
    limit: int = 8,
) -> None:
    """Run intake, sourcing, and scoring. Prints the ranked shortlist."""
    load_repo_env()
    text = jd.read_text(encoding="utf-8") if jd else sys.stdin.read()
    try:
        result = Pipeline(Settings()).find(text, limit)
    except BriefError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=2) from exc
    role = result["role"]
    typer.echo(f"{role['title']}  ({role['id']})")
    for source in result.get("sources", []):
        typer.echo(f"  {source['name']}: {source['status']} — {source['message']}")
    if not result["candidates"]:
        typer.echo("No one passed the must-haves.")
    for candidate in result["candidates"]:
        typer.echo(
            f"{candidate['score']:>3}  {candidate['name']}  {candidate['profile_url']}"
        )
        if candidate["why_match"]:
            typer.echo(f"     {candidate['why_match']}")
    if result["filtered_out"]:
        typer.echo(f"Filtered out: {len(result['filtered_out'])}")


@app.command()
def serve(host: str = "127.0.0.1", port: int = 8000) -> None:
    """Start the API on localhost."""
    import uvicorn

    uvicorn.run("agenthire.main:app", host=host, port=port)


if __name__ == "__main__":
    app()

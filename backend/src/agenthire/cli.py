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
def refresh(role_id: str, limit: int = 8) -> None:
    """Search a saved role again. People already stored keep their status."""
    load_repo_env()
    try:
        result = Pipeline(Settings()).refresh(role_id, limit)
    except BriefError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=2) from exc
    except KeyError as exc:
        typer.echo("Role not found.", err=True)
        raise typer.Exit(code=2) from exc
    typer.echo(f"Added {result['added']}. Already saved: {result['skipped']}.")
    for candidate in result["candidates"]:
        typer.echo(f"{candidate['score']:>3}  {candidate['status']:<12} {candidate['name']}")


@app.command()
def status(candidate_id: str, value: str) -> None:
    """Set sourced, shortlisted, contacted, replied, interview, or rejected."""
    load_repo_env()
    try:
        record = Pipeline(Settings()).store.set_status(candidate_id, value)
    except KeyError as exc:
        typer.echo("Candidate not found.", err=True)
        raise typer.Exit(code=2) from exc
    except ValueError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=2) from exc
    typer.echo(f"{record['name']}: {record['status']}")


@app.command()
def replies() -> None:
    """Check Gmail threads for replies to notes this app sent."""
    from agenthire.mail import DeliveryError, sync_replies

    load_repo_env()
    try:
        result = sync_replies(Pipeline(Settings()))
    except DeliveryError as exc:
        typer.echo(exc.message, err=True)
        raise typer.Exit(code=2) from exc
    typer.echo(f"Checked {result['checked']} sent notes.")
    if not result["replies"]:
        typer.echo("No new replies.")
        return
    for item in result["replies"]:
        typer.echo(f"{item['name']}: {item['note']}")


@app.command("pipeline")
def pipeline_command() -> None:
    """Print how many saved people are in each hiring status."""
    load_repo_env()
    summary = Pipeline(Settings()).store.pipeline_summary()
    for name, count in summary["counts"].items():
        typer.echo(f"{count:>4}  {name}")


@app.command()
def serve(host: str = "127.0.0.1", port: int = 8000) -> None:
    """Start the API on localhost."""
    import uvicorn

    uvicorn.run("agenthire.main:app", host=host, port=port)


if __name__ == "__main__":
    app()

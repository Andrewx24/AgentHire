"""Minimal MCP JSON-RPC endpoint for the recruiting tools.

This speaks the remote MCP subset Claude can call over HTTP: initialize,
tools/list, and tools/call. Hosting it on a public HTTPS URL is a separate step.
"""

from __future__ import annotations

from agenthire.models import BriefError, Profile
from agenthire.pipeline import Pipeline

PROTOCOL = "2025-03-26"

TOOLS = [
    {
        "name": "find_candidates",
        "description": (
            "Extract a structured brief from a job description, search connected "
            "sources, and return a ranked shortlist. Only people returned by a "
            "source are included."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "job_description": {"type": "string"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 15},
            },
            "required": ["job_description"],
            "additionalProperties": False,
        },
    },
    {
        "name": "score_candidate",
        "description": (
            "Score one profile the caller already has against a job description. "
            "Does not invent profile facts."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "job_description": {"type": "string"},
                "name": {"type": "string"},
                "profile_url": {"type": "string"},
                "title": {"type": "string"},
                "company": {"type": "string"},
                "location": {"type": "string"},
                "bio": {"type": "string"},
                "skills": {"type": "array", "items": {"type": "string"}},
                "evidence": {"type": "array", "items": {"type": "string"}},
                "stated_years": {"type": "integer"},
            },
            "required": ["job_description", "name", "profile_url"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_shortlist",
        "description": "Reload a saved shortlist by role id.",
        "inputSchema": {
            "type": "object",
            "properties": {"role_id": {"type": "string"}},
            "required": ["role_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "draft_outreach",
        "description": "Draft a three-step email. Does not send it.",
        "inputSchema": {
            "type": "object",
            "properties": {"candidate_id": {"type": "string"}},
            "required": ["candidate_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "rate_candidate",
        "description": "Store a good_fit, bad_fit, or interviewed decision with a reason.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "candidate_id": {"type": "string"},
                "rating": {"type": "string", "enum": ["good_fit", "bad_fit", "interviewed"]},
                "reason": {"type": "string"},
            },
            "required": ["candidate_id", "rating"],
            "additionalProperties": False,
        },
    },
]


def handle_mcp(message: dict, pipeline: Pipeline) -> dict | None:
    method = message.get("method")
    msg_id = message.get("id")
    if isinstance(method, str) and method.startswith("notifications/"):
        return None
    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "result": {
                "protocolVersion": PROTOCOL,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "agenthire", "version": "0.1.0"},
            },
        }
    if method == "ping":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {"tools": TOOLS}}
    if method == "tools/call":
        params = message.get("params") or {}
        name = params.get("name")
        arguments = params.get("arguments") or {}
        try:
            payload = _call(name, arguments, pipeline)
        except BriefError as exc:
            return _tool_result(msg_id, str(exc), is_error=True)
        except KeyError:
            return _tool_result(msg_id, "That record was not found.", is_error=True)
        except ValueError as exc:
            return _tool_result(msg_id, str(exc), is_error=True)
        return _tool_result(msg_id, payload)
    return {
        "jsonrpc": "2.0",
        "id": msg_id,
        "error": {"code": -32601, "message": f"Unknown method: {method}"},
    }


def _call(name: str, arguments: dict, pipeline: Pipeline):
    if name == "find_candidates":
        result = pipeline.find(arguments.get("job_description", ""), arguments.get("limit") or 8)
        names = [f"{item['name']} ({item['score']})" for item in result["candidates"]]
        summary = (
            "Shortlist from live sources only. Do not add anyone who is not in this list. "
            + (", ".join(names) if names else "No one passed the must-haves.")
        )
        return {"summary": summary, "result": result}
    if name == "score_candidate":
        profile = Profile(
            source="pasted",
            external_id=arguments.get("profile_url") or arguments.get("name") or "pasted",
            name=arguments.get("name") or "",
            profile_url=arguments.get("profile_url") or "",
            title=arguments.get("title") or "",
            company=arguments.get("company") or "",
            location=arguments.get("location") or "",
            bio=arguments.get("bio") or "",
            skills=list(arguments.get("skills") or []),
            evidence_blobs=list(arguments.get("evidence") or []),
            stated_years=arguments.get("stated_years"),
        )
        if not profile.name or not profile.profile_url:
            raise ValueError("name and profile_url are required.")
        return pipeline.score_text(arguments.get("job_description", ""), profile)
    if name == "get_shortlist":
        role_id = arguments.get("role_id") or ""
        return pipeline.store.get_run(role_id)
    if name == "draft_outreach":
        return pipeline.draft_for(arguments.get("candidate_id") or "")
    if name == "rate_candidate":
        return pipeline.store.add_feedback(
            arguments.get("candidate_id") or "",
            arguments.get("rating") or "",
            arguments.get("reason") or "",
        )
    raise ValueError(f"Unknown tool: {name}")


def _tool_result(msg_id, payload, is_error: bool = False) -> dict:
    import json

    if isinstance(payload, str):
        text = payload
    else:
        text = json.dumps(payload, indent=2)
    return {
        "jsonrpc": "2.0",
        "id": msg_id,
        "result": {
            "content": [{"type": "text", "text": text}],
            "isError": is_error,
        },
    }

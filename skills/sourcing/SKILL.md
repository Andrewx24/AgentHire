---
name: sourcing
description: Search GitHub and, when configured, Apollo from a structured brief. Normalize the rows into the shared candidate schema. Use when a brief exists and the user wants real profiles.
---

# Sourcing

Run the search through AgentHire (`POST /api/roles` or the `find_candidates` MCP tool). Do not call ad-hoc web search and present the rows as if they came from this pipeline.

Sources:

- GitHub user search is on by default. A `GITHUB_TOKEN` raises the rate limit. The query uses the primary language, location when the role is not remote, and must-have skills that are not an OR group.
- Apollo runs only when `APOLLO_API_KEY` is set. Otherwise the source status is `disconnected`.
- There is no LinkedIn source.

Keep every returned profile's `profile_url`. Drop rows with no link. Deduplicate on the URL. Do not add anyone who was not in the source payload.

Read `sources` on the response. If GitHub is `error`, show that message and do not substitute made-up names.

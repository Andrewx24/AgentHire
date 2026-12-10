# AgentHire

Paste a job description. Get a ranked shortlist of real public profiles, with a score, evidence quotes, and the gaps.

The people come from GitHub search (and Apollo, if you add a key). The app does not invent candidates to fill a list.

## Run it

Backend, from `backend/`:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
agenthire serve
```

The API listens on `http://127.0.0.1:8000`.

Frontend, from `frontend/`:

```bash
npm install
npm run dev
```

Open `http://localhost:3000`.

Copy `.env.example` to `.env` if you want a GitHub token, an Apollo key, or a sender name for drafts.

```bash
GITHUB_TOKEN=          # optional; public search works with a low rate limit
APOLLO_API_KEY=        # optional; Apollo is skipped without it
SENDER_NAME=
SENDER_COMPANY=
PHYSICAL_ADDRESS=
```

A file works too:

```bash
agenthire find --jd role.txt
```

## A search

1. Paste the job description on Find.
2. The brief pulls must-haves, nice-to-haves, deal-breakers, years, and location out of that text.
3. GitHub user search runs with the primary language and the concrete must-have skills. Senior, staff, lead, and principal titles ask for accounts with more than five repositories. A profile that says it is still learning scores lower on those roles. "Machine learning" is not treated as "still learning."
4. Anyone missing an observable must-have is filtered out and listed with the reason.
5. The rest are scored and saved. Reload the shortlist from Recent, or open `data/roles/<role_id>/candidates.json`.

Rate someone as a good fit, not a fit, or interviewed, with a reason. The next search reads those decisions. Overlap with skills from people you marked as a good fit can nudge a later score. It does not override a failed must-have.

Draft outreach from a card when you want copy. **Mark reviewed** stores your approval. It does not send mail. `POST /api/outreach/{id}/send` returns 409 until a mailbox exists, and this build does not connect one.

## Connectors

| Source | What it does |
| --- | --- |
| GitHub | Live user search. Limited without `GITHUB_TOKEN`. |
| Apollo | People search when `APOLLO_API_KEY` is set. |
| Gmail | Off. Drafts stay in SQLite. |

The same pipeline is available to an MCP client at `POST /mcp` (`find_candidates`, `score_candidate`, `get_shortlist`, `draft_outreach`, `rate_candidate`). Pointing Claude chat at it still needs a public HTTPS host. That host is not part of this repo.

## Rules that are enforced in code

- No invented profiles. An empty source returns an empty shortlist.
- Protected characteristics in a job description become warnings, not filters, and they do not change a score.
- Years count only when the profile states them. Account age is ignored.
- Evidence quotes are substrings of the profile.
- A long comma-separated bio is discounted.
- Outreach cannot be sent from this build.

Standing instructions for an assistant live in `CLAUDE.md`. Task skills live in `skills/`.

## Tests

```bash
cd backend && .venv/bin/pytest
```

## Cost

GitHub search is free with a personal token. There is no required paid model call: scoring is deterministic. Apollo is optional and billed by Apollo if you use it. This is meant to stay cheaper than a Juicebox seat for a low volume of roles; compare it with the plan you actually pay for, not a guessed list price.

## Not in this branch

- Sending email through Gmail
- A public URL for the MCP connector in Claude chat
- LinkedIn
- The Figma file itself (the three screens here are Find, Shortlist, and Connectors)

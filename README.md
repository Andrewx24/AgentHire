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

Move a person through Shortlist, Contacted, Replied, Interview, or Rejected. Log a reply with the note they actually sent. Pipeline shows those statuses. **Refresh search** runs the same job description again and only adds people who were not already saved. Existing scores, ratings, and statuses stay.

Draft outreach from a card when you want copy. **Mark reviewed** stores your approval. It does not send mail. **Send next step** sends one step through Gmail only when all of these are true: the draft is reviewed, `[Your name]` and `[Your mailing address]` are filled, the profile has a public email, and `GMAIL_ACCESS_TOKEN` is set. Otherwise the API returns 409 and nothing is sent. A second click sends the next unsent step. Follow-ups are not sent on their own.

**Check Gmail for replies** on Connectors reads threads for notes this app already sent. A reply snippet is stored and the person is marked replied. The check does not send mail. `agenthire replies` does the same thing from the command line.

## Connectors

| Source | What it does |
| --- | --- |
| GitHub | Live user search. Limited without `GITHUB_TOKEN`. |
| Apollo | People search when `APOLLO_API_KEY` is set. |
| Gmail | Sends one reviewed step when `GMAIL_ACCESS_TOKEN` is set. Off until then. |

The same pipeline is available to an MCP client at `POST /mcp` (`find_candidates`, `score_candidate`, `get_shortlist`, `draft_outreach`, `rate_candidate`, `set_status`, `record_reply`, `refresh_role`, `pipeline`, `sync_replies`). Claude Code can call that local URL. Claude chat needs a public HTTPS host, which this repo does not run.

## Rules that are enforced in code

- No invented profiles. An empty source returns an empty shortlist.
- Protected characteristics in a job description become warnings, not filters, and they do not change a score.
- Years count only when the profile states them. Account age is ignored.
- Evidence quotes are substrings of the profile.
- A long comma-separated bio is discounted.
- Outreach is sent only after review, one step at a time, and only with a public email and `GMAIL_ACCESS_TOKEN`. Approval alone does not send.

Standing instructions for an assistant live in `CLAUDE.md`. Task skills live in `skills/`.

## Tests

```bash
cd backend && .venv/bin/pytest
```

## Rate limits

GitHub search without a token is about 10 requests a minute. With a personal token it is about 30 search requests a minute. This app does not retry in a loop and does not scrape LinkedIn. Gmail sends one step per click. Do not point a cron job at send.

## Cost

Scoring does not call a paid model. GitHub search is free with a personal token. Apollo is optional and billed by Apollo only if you set a key.

Juicebox's public list price, checked against write-ups of juicebox.ai/pricing in October and November 2026, is $119 per seat a month on the Starter plan billed monthly, or $99 billed yearly. Growth is $199 or $179. An agent add-on is listed at $199 a month. Those pages are secondary; confirm the live price before you compare a quote. For a few roles a month, AgentHire's required spend is $0 plus whatever Apollo credits you choose to buy.

## Still needs an account or a host

- `GMAIL_ACCESS_TOKEN` is not minted here. Sending and reply checks stay off until you set one.
- A public HTTPS URL so Claude chat can add this MCP server. Local `POST /mcp` is what Claude Code can use.
- LinkedIn. Do not scrape it.
- The Figma file is the design source (https://www.figma.com/design/i3vmfDMDhKIBg7gpTmlD8R). These screens are the running app.

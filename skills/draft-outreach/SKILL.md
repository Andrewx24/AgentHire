---
name: draft-outreach
description: Draft a three-step recruiting email from a saved candidate and role. Use when the user wants outreach copy. Does not send email.
---

# Draft outreach

Call `POST /api/candidates/{candidate_id}/outreach`. Show the three steps: the first note, a follow-up around day 4, and a close-the-loop note around day 7.

The draft may mention only details that are on the saved profile (a repository line, a skill the score quoted, the person's name). It includes a sender line, a mailing address, and an opt-out line. Placeholders `[Your name]` and `[Your mailing address]` stay until the user replaces them.

Do not send unless the user explicitly asks to send one step. Approval (`POST /api/outreach/{id}/approve`) only marks the draft reviewed. `POST /api/outreach/{id}/send` sends the next unsent step through Gmail only when the draft is reviewed, the placeholders are filled, the profile has a public email, and `GMAIL_ACCESS_TOKEN` is set. Otherwise it returns 409 and nothing is sent. Do not call it in a loop.

If the user has not chosen a candidate from a shortlist, ask which person. Do not draft for someone who was not sourced or pasted.

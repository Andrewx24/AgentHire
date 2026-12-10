---
name: find-candidates
description: Run the full loop from a raw job description to a ranked shortlist with evidence. Use when the user says "find candidates" or pastes a job description and wants people.
---

# Find candidates

One call: `POST /api/roles` with the raw job description and a limit (default 8, max 15).

Then show, in order:

1. The title, location, and remote policy from the brief
2. Must-haves, nice-to-haves, deal-breakers, and any compliance warnings
3. Each source's status, message, and query
4. The ranked people: score, name, profile link, why, evidence quotes, and missing items
5. How many were filtered out, and why, when the ranked list is empty or the user asks

Say clearly when nobody passed. Do not add names to make the list look full.

Offer to rate a person (`good_fit`, `bad_fit`, `interviewed`) or draft outreach. Do those only after the user picks someone.

Saved shortlists reload with `GET /api/roles/{role_id}` or the `get_shortlist` tool.

---
name: score-candidate
description: Score one real profile against a structured brief and return evidence, gaps, and a 0-100 score. Use when a profile and a job description or brief are both available.
---

# Score a candidate

Use `POST /api/score` with the job description and only the fields the user or a source provided: name, profile URL, title, company, location, bio, skills, evidence quotes, and stated years.

Rules:

- Quote evidence from the profile text. If you cannot quote it, it is not evidence.
- Fail the hard filter when an observable must-have skill is absent, an excluded skill is present, stated years are below the bar, or a known location conflicts with an onsite or hybrid role.
- Leave unstated years in `missing`. Do not infer them.
- Ignore protected characteristics. They must not change the score.
- Discount a bio that is a long comma-separated skill list with no supporting work.
- Do not raise a score to be encouraging.

Return the API's `score` object. If the API is down, apply the stages in `CLAUDE.md` to the pasted profile and label the result as unscored-by-API. Still do not invent facts.

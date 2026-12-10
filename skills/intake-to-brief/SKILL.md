---
name: intake-to-brief
description: Turn a job description into a structured must-have checklist, search keywords, and title variants. Use when the user pastes a job description or asks for a recruiting brief.
---

# Intake to brief

Call `POST /api/briefs` on the AgentHire API (`http://127.0.0.1:8000` unless another host is configured) with the job description. Return that JSON. Do not add requirements that are not in the text.

The checklist has to include:

- Must-haves: skills, years, location, and remote or onsite rules that the description actually states
- Nice-to-haves
- Deal-breakers and excluded skills (`no PHP` excludes PHP)
- Title variants and search keywords
- `compliance_warnings` when a line filters on a protected characteristic. Those lines are not requirements.

If the API responds that the description has no concrete skill, tell the user. Do not invent a skill to make the search run.

If the API is down, say so. You may mark up the text into the same headings by hand, using only words from the description, and you still may not start a search.

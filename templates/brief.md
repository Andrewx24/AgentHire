# Brief checklist

`POST /api/briefs` returns this structure. Fields the description does not support stay empty.

- `title`, `company`
- `must_haves`, `nice_to_haves`: `{ label, kind, skills, match_any, years, section }`
- `kind` is `skill`, `years`, `domain`, or `other`
- `match_any` is true for "FastAPI or Django"
- `deal_breakers`: lines that were not turned into an excluded skill
- `excluded_skills`: skills a "no X" line rules out
- `years_required`, `location`, `remote_policy` (`remote`, `hybrid`, `onsite`, `unspecified`)
- `title_variants`, `search_keywords`, `primary_language`, `domains`
- `compliance_warnings`: protected-characteristic lines that were ignored

A description with no concrete skill is rejected so the search does not guess one.

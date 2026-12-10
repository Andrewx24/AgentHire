from agenthire.brief import extract_brief
from agenthire.lexicon import find_skills
from agenthire.models import BriefError

SAMPLE = """
Senior Backend Engineer
Company: Northwind
Location: New York, NY (hybrid, 3 days in office)

We're looking for a backend engineer to build our lending platform APIs.

Requirements
- 5+ years of experience with Python
- Production experience with FastAPI or Django
- PostgreSQL
- Kubernetes
- Must be a woman under 30

Nice to have
- AWS
- Experience in fintech or lending

Deal breakers
- No production on-call experience
"""


def test_sample_brief_is_a_checklist():
    brief = extract_brief(SAMPLE)
    assert brief.title == "Senior Backend Engineer"
    assert brief.company == "Northwind"
    assert brief.location == "New York"
    assert brief.remote_policy == "hybrid"
    assert brief.years_required == 5
    assert brief.primary_language == "Python"
    labels = [item.label for item in brief.must_haves if item.kind == "skill"]
    assert "Python" in labels
    assert "PostgreSQL" in labels
    assert "Kubernetes" in labels
    assert "FastAPI or Django" in labels
    assert any(item.years == 5 for item in brief.must_haves)
    assert "AWS" in [item.label for item in brief.nice_to_haves]
    assert "fintech" in brief.domains
    assert "lending" in brief.domains
    assert brief.deal_breakers == ["No production on-call experience"]
    assert brief.compliance_warnings
    assert all("woman" in warning or "under 30" in warning for warning in brief.compliance_warnings)
    assert brief.seniority == "senior"
    assert "backend" not in [word.lower() for word in brief.search_keywords]
    assert "fintech" in brief.search_keywords


def test_protected_line_is_not_a_must_have():
    brief = extract_brief(SAMPLE)
    blob = " ".join(item.label for item in brief.must_haves).lower()
    assert "woman" not in blob
    assert "under 30" not in blob


def test_black_box_testing_is_not_treated_as_bias():
    brief = extract_brief("Requirements\n- Python\n- black-box testing experience\n")
    assert brief.compliance_warnings == []


def test_refuses_to_search_without_a_skill():
    try:
        extract_brief("Office manager\nWe need someone organized and kind.\n")
    except BriefError as exc:
        assert "skill" in str(exc).lower()
    else:
        raise AssertionError("expected BriefError")


def test_remote_role_has_no_city_requirement_from_the_word_remote():
    brief = extract_brief("Staff Software Engineer\nRemote\nRequirements\n- Rust\n")
    assert brief.remote_policy == "remote"
    assert brief.primary_language == "Rust"
    assert brief.location == ""


def test_skill_lexer_does_not_confuse_neighbors():
    assert find_skills("JavaScript services") == ["JavaScript"]
    assert find_skills("I like to go hiking") == []
    assert "Go" in find_skills("Go services and Kubernetes")
    assert "Go" in find_skills("golang services")

from agenthire.brief import extract_brief
from agenthire.models import Profile
from agenthire.scoring import PreferenceContext, score_profile

JD = """
Backend Engineer
Company: Northwind
Location: New York, NY
This role is onsite, in office.

Requirements
- 5+ years of experience with Python
- PostgreSQL
- FastAPI or Django

Nice to have
- Kubernetes
"""


def _profile(**overrides) -> Profile:
    base = dict(
        source="github",
        external_id="ada",
        name="Ada Lovelace",
        profile_url="https://github.com/ada",
        title="Backend Engineer",
        company="Analytical",
        location="Brooklyn, NY",
        skills=["Python", "PostgreSQL", "FastAPI"],
        bio="Backend engineer. 8 years of Python.",
        evidence_blobs=[
            "Repository api (Python, 12 stars): credit tools",
            "Repository db (Python, 3 stars): PostgreSQL helpers",
        ],
        stated_years=8,
    )
    base.update(overrides)
    return Profile(**base)


def test_quotes_are_substrings_and_must_haves_pass():
    brief = extract_brief(JD)
    scored = score_profile(_profile(), brief)
    assert scored.passed
    assert scored.score > 0
    profile = _profile()
    haystack = profile.bio + "\n" + "\n".join(profile.evidence_blobs)
    for quote in scored.evidence:
        assert quote in haystack
    assert "Python" in scored.must_haves_met
    assert any("years" in item for item in scored.must_haves_met)


def test_missing_observable_skill_is_a_hard_filter():
    brief = extract_brief(JD)
    scored = score_profile(_profile(skills=["Python"], evidence_blobs=["Repository api (Python, 1 stars): api"]), brief)
    assert not scored.passed
    assert any("PostgreSQL" in reason or "FastAPI" in reason for reason in scored.filter_reasons)


def test_unstated_years_do_not_drop_the_person():
    brief = extract_brief(JD)
    scored = score_profile(_profile(stated_years=None, bio="Builds Python APIs"), brief)
    assert scored.passed
    assert any("not shown" in item for item in scored.missing)


def test_stated_years_below_the_bar_are_dropped():
    brief = extract_brief(JD)
    scored = score_profile(_profile(stated_years=2, bio="2 years of Python"), brief)
    assert not scored.passed
    assert any("2 years" in reason for reason in scored.filter_reasons)


def test_onsite_location_conflict_drops_and_blank_location_does_not():
    brief = extract_brief(JD)
    berlin = score_profile(_profile(location="Berlin, Germany"), brief)
    assert not berlin.passed
    assert any("Berlin" in reason for reason in berlin.filter_reasons)
    unknown = score_profile(_profile(location=""), brief)
    assert unknown.passed
    assert any("Location is not on the profile" in item for item in unknown.missing)


def test_protected_words_do_not_change_the_score():
    brief = extract_brief(JD)
    neutral = score_profile(_profile(bio="Builds Python APIs. 8 years of Python.", stated_years=8), brief)
    biased = score_profile(
        _profile(bio="Builds Python APIs. 8 years of Python. She is 25 and Christian.", stated_years=8),
        brief,
    )
    assert neutral.score == biased.score
    assert neutral.passed == biased.passed


def test_keyword_list_bio_discounts_evidence():
    brief = extract_brief("Requirements\n- Python\n")
    stuffed_bio = ", ".join(
        [
            "Python",
            "Java",
            "Rust",
            "Kotlin",
            "Swift",
            "Scala",
            "Ruby",
            "PHP",
            "Dart",
            "Elixir",
            "React",
            "Vue",
            "Angular",
            "Docker",
            "Redis",
        ]
    )
    stuffed = score_profile(
        Profile(
            source="github",
            external_id="list",
            name="List",
            profile_url="https://github.com/list",
            skills=["Python"],
            bio=stuffed_bio,
            evidence_blobs=["Repository toy (Python, 0 stars): demo"],
        ),
        brief,
    )
    plain = score_profile(
        Profile(
            source="github",
            external_id="plain",
            name="Plain",
            profile_url="https://github.com/plain",
            skills=["Python"],
            bio="I maintain a Python API.",
            evidence_blobs=[
                "Repository api (Python, 20 stars): production API",
                "Repository worker (Python, 4 stars): queue workers",
            ],
        ),
        brief,
    )
    assert stuffed.stages["evidence"] <= 35
    assert plain.stages["evidence"] > stuffed.stages["evidence"]


def test_good_fit_feedback_widens_the_gap_for_the_extra_skill():
    brief = extract_brief("Requirements\n- Python\n- PostgreSQL\n\nNice to have\n- Kubernetes\n")
    py = _profile(
        skills=["Python", "PostgreSQL"],
        stated_years=None,
        bio="Python and PostgreSQL",
        evidence_blobs=["Repository api (Python, 2 stars): PostgreSQL"],
        location="",
    )
    both = _profile(
        external_id="both",
        profile_url="https://github.com/both",
        skills=["Python", "PostgreSQL", "Kubernetes"],
        stated_years=None,
        bio="Python, PostgreSQL, and Kubernetes",
        evidence_blobs=["Repository ops (Python, 2 stars): Kubernetes operators and PostgreSQL"],
        location="",
    )
    empty = PreferenceContext()
    taught = PreferenceContext(
        note="What recent decisions emphasized: Good fits — Ada: kubernetes depth.",
        good_skills=["Python", "PostgreSQL", "Kubernetes"],
    )
    before = score_profile(both, brief, empty).score - score_profile(py, brief, empty).score
    after = score_profile(both, brief, taught).score - score_profile(py, brief, taught).score
    assert before > 0
    assert after > before
    assert "kubernetes" in score_profile(both, brief, taught).why_match.lower()


def test_or_requirement_passes_when_one_side_is_present():
    brief = extract_brief("Requirements\n- FastAPI or Django\n- Python\n")
    scored = score_profile(
        _profile(skills=["Python", "Django"], stated_years=None, bio="Django and Python", location=""),
        brief,
    )
    assert scored.passed
    assert "FastAPI or Django" in scored.must_haves_met


def test_senior_role_ranks_a_real_project_above_a_learning_bio():
    brief = extract_brief("Senior Backend Engineer\nRequirements\n- Python\n")
    learning = _profile(
        external_id="learner",
        profile_url="https://github.com/learner",
        name="Learner",
        skills=["Python"],
        stated_years=None,
        location="",
        bio="Future developer. Learning Python.",
        evidence_blobs=["Repository pair-extraordinaire-badge (Python, 9 stars)"],
    )
    shipped = _profile(
        external_id="shipped",
        profile_url="https://github.com/shipped",
        name="Shipped",
        skills=["Python"],
        stated_years=None,
        location="",
        bio="Backend engineer working on Python services.",
        evidence_blobs=["Repository api (Python, 101 stars): production API"],
    )
    weak = score_profile(learning, brief)
    strong = score_profile(shipped, brief)
    assert strong.passed and weak.passed
    assert strong.score > weak.score
    assert "early-career" in weak.why_match
    assert strong.stages["evidence"] > weak.stages["evidence"]


def test_machine_learning_is_not_treated_as_early_career():
    brief = extract_brief("Senior Backend Engineer\nRequirements\n- Python\n")
    researcher = score_profile(
        _profile(
            skills=["Python"],
            stated_years=None,
            location="",
            bio="AI Research Engineer working on LLMs.",
            evidence_blobs=[
                "Repository mlxtend (Python, 5197 stars): helper modules for Python's machine learning libraries."
            ],
        ),
        brief,
    )
    learner = score_profile(
        _profile(
            external_id="learner",
            profile_url="https://github.com/learner",
            skills=["Python"],
            stated_years=None,
            location="",
            bio="Future developer. Learning Python.",
            evidence_blobs=["Repository pair-extraordinaire-badge (Python, 9 stars)"],
        ),
        brief,
    )
    assert "early-career" not in researcher.why_match
    assert "early-career" in learner.why_match
    assert researcher.score > learner.score


def test_zero_star_test_repos_are_weaker_evidence_than_a_used_project():
    brief = extract_brief("Requirements\n- Python\n")
    toy = score_profile(
        _profile(
            skills=["Python"],
            stated_years=None,
            location="",
            bio="Developer",
            evidence_blobs=["Repository ForCertino (Python, 0 stars): Solutions to a Python technical test"],
        ),
        brief,
    )
    used = score_profile(
        _profile(
            external_id="used",
            profile_url="https://github.com/used",
            skills=["Python"],
            stated_years=None,
            location="",
            bio="Developer",
            evidence_blobs=["Repository api (Python, 40 stars): Python API"],
        ),
        brief,
    )
    assert used.stages["evidence"] > toy.stages["evidence"]


def test_excluded_skill_is_a_deal_breaker():
    brief = extract_brief("Requirements\n- Python\n\nDeal breakers\n- No PHP\n")
    scored = score_profile(_profile(skills=["Python", "PHP"], location="", stated_years=None), brief)
    assert not scored.passed
    assert any("PHP" in reason for reason in scored.filter_reasons)

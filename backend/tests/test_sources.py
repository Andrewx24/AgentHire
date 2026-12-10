import httpx

from agenthire.brief import extract_brief
from agenthire.config import Settings
from agenthire.sourcing.apollo import ApolloSource, normalize_apollo_person
from agenthire.sourcing.github import GitHubSource, build_queries, normalize_github_user

JD = "Senior Backend Engineer\nLocation: New York\nOnsite, in office.\nRequirements\n- Python\n"


def test_account_age_is_not_years_of_experience():
    profile = normalize_github_user(
        {
            "login": "octo",
            "name": "Octo",
            "bio": "Builds tools",
            "html_url": "https://github.com/octo",
            "created_at": "2012-01-01T00:00:00Z",
            "company": "@widgets",
            "location": "New York",
        },
        [
            {
                "name": "api",
                "fork": False,
                "language": "Python",
                "description": "PostgreSQL API",
                "stargazers_count": 4,
            },
            {"name": "forked", "fork": True, "language": "PHP", "description": "ignore"},
        ],
    )
    assert profile.stated_years is None
    assert profile.company == "widgets"
    assert "Python" in profile.skills
    assert "PHP" not in profile.skills
    assert any("Repository api (Python, 4 stars)" in blob for blob in profile.evidence_blobs)
    stated = normalize_github_user(
        {"login": "octo", "bio": "8 years of Python", "html_url": "https://github.com/octo"},
        [],
    )
    assert stated.stated_years == 8


def test_senior_query_skips_generic_title_words():
    brief = extract_brief("Senior Backend Engineer\nRemote\nRequirements\n- Python\n")
    query = build_queries(brief)[0]
    assert "repos:>5" in query
    assert "language:Python" in query
    assert "backend" not in query.lower()


def test_framework_must_have_is_part_of_the_search():
    brief = extract_brief("Backend Engineer\nRemote\nRequirements\n- Python\n- FastAPI\n")
    queries = build_queries(brief)
    assert "language:Python" in queries[0]
    assert "FastAPI" in queries[0]
    either = extract_brief("Requirements\n- Python\n- FastAPI or Django\n")
    assert "FastAPI" not in build_queries(either)[0]
    assert "Django" not in build_queries(either)[0]


def test_queries_keep_location_for_onsite_and_drop_it_for_remote():
    onsite = extract_brief(JD)
    remote = extract_brief("Backend Engineer\nRemote\nRequirements\n- Python\n")
    assert any('location:"New York"' in query for query in build_queries(onsite))
    assert all("location:" not in query for query in build_queries(remote))
    assert any("language:Python" in query for query in build_queries(remote))


def test_github_search_hydrates_real_payloads_and_stops_on_rate_limit():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/search/users":
            if "location:" in request.url.params["q"]:
                return httpx.Response(200, json={"items": []})
            return httpx.Response(200, json={"items": [{"login": "ada"}]})
        if request.url.path == "/users/ada":
            return httpx.Response(
                200,
                json={
                    "login": "ada",
                    "name": "Ada Lovelace",
                    "bio": "Python engineer",
                    "html_url": "https://github.com/ada",
                    "location": "London",
                },
            )
        if request.url.path == "/users/ada/repos":
            return httpx.Response(
                200,
                json=[
                    {
                        "name": "engine",
                        "fork": False,
                        "language": "Python",
                        "description": "analytical engine",
                        "stargazers_count": 9,
                    }
                ],
            )
        return httpx.Response(404)

    settings = Settings(github_api="https://api.github.com")
    client = httpx.Client(transport=httpx.MockTransport(handler))
    result = GitHubSource(settings, client).search(extract_brief(JD), 5)
    assert result.status == "ok"
    assert [person.name for person in result.candidates] == ["Ada Lovelace"]
    assert result.candidates[0].profile_url == "https://github.com/ada"
    assert "Python" in result.candidates[0].skills

    def limited(request: httpx.Request) -> httpx.Response:
        return httpx.Response(403, json={"message": "API rate limit exceeded"})

    blocked = GitHubSource(
        settings, httpx.Client(transport=httpx.MockTransport(limited))
    ).search(extract_brief(JD), 5)
    assert blocked.status == "error"
    assert blocked.candidates == []
    assert "rate limit" in blocked.message.lower()


def test_apollo_without_a_key_does_not_call_the_network():
    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError(f"unexpected request {request.url}")

    result = ApolloSource(
        Settings(apollo_api_key=""),
        httpx.Client(transport=httpx.MockTransport(handler)),
    ).search(extract_brief(JD), 5)
    assert result.status == "disconnected"
    assert result.candidates == []


def test_apollo_normalizer_requires_a_profile_link():
    assert normalize_apollo_person({"name": "No Link", "title": "Engineer"}) is None
    profile = normalize_apollo_person(
        {
            "id": "p1",
            "name": "Grace Hopper",
            "title": "Engineer",
            "headline": "10 years of Python",
            "linkedin_url": "https://www.linkedin.com/in/grace",
            "city": "New York",
            "organization": {"name": "Navy"},
            "email": "email_not_unlocked",
        }
    )
    assert profile is not None
    assert profile.profile_url.endswith("/grace")
    assert profile.email is None
    assert profile.stated_years == 10
    assert profile.company == "Navy"

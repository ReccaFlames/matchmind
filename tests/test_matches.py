from collections.abc import Callable

import httpx2
import pytest
from pydantic import ValidationError

from matchmind.config import Settings
from matchmind.tools.matches import (
    ListMatchesInput,
    ListMatchesOutput,
    ToolError,
    list_matches,
)

PARAMS = ListMatchesInput(competition="premier-league", season="2026-2027")

MATCH = {
    "id": 1,
    "competition": "premier-league",
    "season": "2026-2027",
    "stage": "Regular season",
    "round": 1,
    "status": "finished",
    "kickoff_at": "2026-08-15T14:00:00Z",
    "home_team": "Home FC",
    "away_team": "Away FC",
    "home_team_slug": "home-fc",
    "away_team_slug": "away-fc",
    "home_goals": 1,
    "away_goals": 0,
    "first_team_to_score": "Home FC",
    "first_goal_minute": "45+4",
    "source_url": "https://example.com/1",
}


@pytest.fixture(autouse=True)
def api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(Settings.model_config, "env_file", None)  # ignore local .env
    monkeypatch.setenv("WHISTLEPRINT_API_KEY", "test-key")


def run(
    handler: Callable[[httpx2.Request], httpx2.Response],
    params: ListMatchesInput = PARAMS,
) -> ListMatchesOutput | ToolError:
    with httpx2.Client(transport=httpx2.MockTransport(handler)) as client:
        return list_matches(params, client)


def matches_response(*matches: dict, next_cursor: str | None = None) -> httpx2.Response:
    return httpx2.Response(
        200,
        json={
            "data": list(matches),
            "pagination": {"limit": 20, "next_cursor": next_cursor},
            "freshness": [],
        },
    )


def test_sends_request_and_parses_matches() -> None:
    requests: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        requests.append(request)
        return matches_response(MATCH, next_cursor="abc")

    result = run(handler)

    assert isinstance(result, ListMatchesOutput)
    assert result.matches[0].first_goal_minute == "45+4"
    assert result.next_cursor == "abc"
    assert requests[0].url.path == "/api/v1/matches"
    assert requests[0].headers["X-API-Key"] == "test-key"
    assert dict(requests[0].url.params) == {
        "competition": "premier-league",
        "season": "2026-2027",
        "order": "asc",
        "limit": "20",
    }


def test_sends_team_and_status() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        assert request.url.params["team"] == "arsenal-fc"
        assert request.url.params["status"] == "finished"
        return matches_response()

    params = ListMatchesInput(
        competition="premier-league",
        season="2026-2027",
        team="arsenal-fc",
        status="finished",
    )

    assert run(handler, params) == ListMatchesOutput(matches=[])


def test_rejects_unknown_status() -> None:
    with pytest.raises(ValidationError):
        ListMatchesInput(
            competition="premier-league", season="2026-2027", status="live"
        )


def test_sends_cursor() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        assert request.url.params["cursor"] == "abc"
        return matches_response()

    result = run(handler, PARAMS.model_copy(update={"cursor": "abc"}))

    assert result == ListMatchesOutput(matches=[])


def test_accepts_match_without_kickoff() -> None:
    match = MATCH | {"status": "inactive", "kickoff_at": None}

    result = run(lambda _: matches_response(match))

    assert isinstance(result, ListMatchesOutput)
    assert result.matches[0].kickoff_at is None


def test_api_error_keeps_guidance() -> None:
    problem = {
        "detail": "Unknown competition: la-liga",
        "valid_values": ["ekstraklasa", "premier-league"],
        "hint": "Use a slug from list_competitions.",
    }

    result = run(lambda _: httpx2.Response(404, json=problem))

    assert isinstance(result, ToolError)
    assert result.error == "api_error"
    assert "HTTP 404" in result.detail
    assert "Unknown competition: la-liga" in result.detail
    assert "ekstraklasa" in result.detail


def test_api_error_without_json_body() -> None:
    result = run(lambda _: httpx2.Response(502, text="Bad gateway"))

    assert result == ToolError(error="api_error", detail="HTTP 502")


def test_unreachable_api() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ConnectError("connection refused", request=request)

    assert run(handler) == ToolError(
        error="api_unreachable",
        detail="Could not reach the match API. Try again later.",
    )


@pytest.mark.parametrize("body", ["not json", "{}"])
def test_invalid_response(body: str) -> None:
    result = run(lambda _: httpx2.Response(200, text=body))

    assert result == ToolError(
        error="invalid_response",
        detail="The match API returned data in an unexpected format.",
    )


def test_missing_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("WHISTLEPRINT_API_KEY")

    result = list_matches(PARAMS)

    assert isinstance(result, ToolError)
    assert result.error == "missing_api_key"


def test_rejects_malformed_season() -> None:
    with pytest.raises(ValidationError):
        ListMatchesInput(competition="premier-league", season="2026/27")

import logging
from datetime import datetime
from enum import StrEnum

import httpx2
from pydantic import BaseModel, Field

from matchmind.config import Settings

BASE_URL = "https://football.whistleprint.dev/api/v1"

logger = logging.getLogger(__name__)


class MatchOrder(StrEnum):
    ASC = "asc"
    DESC = "desc"


class MatchStatus(StrEnum):
    FINISHED = "finished"
    SCHEDULED = "scheduled"
    INACTIVE = "inactive"


class ListMatchesInput(BaseModel):
    """List football matches from whistleprint.dev."""

    competition: str = Field(description="Competition slug, e.g. 'premier-league'.")
    season: str = Field(
        pattern=r"^\d{4}(?:-\d{4})?$",
        description=(
            "Season in the competition's format: '2026-2027' (split) "
            "or '2026' (calendar year)."
        ),
    )
    team: str | None = Field(
        default=None,
        description=(
            "Only matches of this team, home or away. A full slug, e.g. "
            "'arsenal-fc', matches exactly that team; other text, e.g. 'arsenal', "
            "matches any team whose name or slug contains it. Omit for all teams."
        ),
    )
    status: MatchStatus | None = Field(
        default=None,
        description=(
            "Only matches with this status: 'finished' for results, 'scheduled' for "
            "upcoming fixtures, 'inactive' for postponed, suspended or cancelled "
            "matches. Omit for all statuses."
        ),
    )
    order: MatchOrder = Field(
        default=MatchOrder.ASC,
        description="Kickoff order: 'asc' for earliest first, 'desc' for latest first.",
    )
    limit: int = Field(
        default=20,
        ge=1,
        le=100,
        description="Maximum number of matches to return.",
    )
    cursor: str | None = Field(
        default=None,
        description=(
            "next_cursor from the previous result, to get the next page. "
            "Repeat the same filters and order."
        ),
    )


class Match(BaseModel):
    id: int
    competition: str
    season: str
    stage: str
    round: int | None = None
    status: str = Field(
        description=(
            "finished, scheduled, or inactive (postponed, suspended or cancelled)."
        )
    )
    kickoff_at: datetime | None = None
    home_team: str
    away_team: str
    home_team_slug: str
    away_team_slug: str
    home_goals: int | None = None
    away_goals: int | None = None
    first_team_to_score: str | None = None
    first_goal_minute: str | None = None  # string: can be "45+4"
    source_url: str


class ListMatchesOutput(BaseModel):
    matches: list[Match]
    next_cursor: str | None = None


class ToolError(BaseModel):
    error: str
    detail: str


class _Pagination(BaseModel):
    next_cursor: str | None


class _MatchesResponse(BaseModel):
    data: list[Match]
    pagination: _Pagination


def list_matches(
    params: ListMatchesInput,
    client: httpx2.Client | None = None,
) -> ListMatchesOutput | ToolError:
    """Fetch matches for a competition and season, optionally by team and status.

    Returns a typed error instead of raising, so an agent can react
    to API failures in-band.
    """
    api_key = Settings().whistleprint_api_key.get_secret_value()
    if not api_key:
        return ToolError(
            error="missing_api_key", detail="WHISTLEPRINT_API_KEY is not set."
        )

    owns_client = client is None
    client = client or httpx2.Client(timeout=10.0)
    try:
        response = client.get(
            f"{BASE_URL}/matches",
            params=params.model_dump(mode="json", exclude_none=True),
            headers={"X-API-Key": api_key},
        )
        response.raise_for_status()
        payload = _MatchesResponse.model_validate_json(response.content)
    except httpx2.HTTPStatusError as exc:
        return ToolError(error="api_error", detail=_describe_error(exc.response))
    except httpx2.HTTPError as exc:
        # Type only: the message can quote request headers, including the key.
        logger.warning("Match API request failed: %s", type(exc).__name__)
        return ToolError(
            error="api_unreachable",
            detail="Could not reach the match API. Try again later.",
        )
    except ValueError as exc:  # includes pydantic.ValidationError
        logger.warning("Match API returned an unexpected response: %s", exc)
        return ToolError(
            error="invalid_response",
            detail="The match API returned data in an unexpected format.",
        )
    finally:
        if owns_client:
            client.close()

    return ListMatchesOutput(
        matches=payload.data, next_cursor=payload.pagination.next_cursor
    )


def _describe_error(response: httpx2.Response) -> str:
    """Keep the API's guidance (RFC 9457 body) so an agent can fix its call."""
    summary = f"HTTP {response.status_code}"
    try:
        problem = response.json()
    except ValueError:
        return summary
    if not isinstance(problem, dict):
        return summary

    parts = [summary]
    if detail := problem.get("detail"):
        parts.append(str(detail))
    if valid_values := problem.get("valid_values"):
        parts.append(f"Valid values: {valid_values}")
    if hint := problem.get("hint"):
        parts.append(str(hint))
    return " | ".join(parts)

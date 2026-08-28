"""Typed GraphQL adapter for the STRATZ API."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Final

from pydantic import JsonValue, SecretStr, ValidationError

from dota2_team_analyzer.exceptions import InsufficientDataError, StratzError
from dota2_team_analyzer.models import (
    ConstantsResponse,
    GraphQLErrorItem,
    HeroConstant,
    Match,
    MatchResponse,
    PlayerHistory,
    PlayerHistoryResponse,
)
from dota2_team_analyzer.transport import JsonTransport

STRATZ_GRAPHQL_URL: Final = "https://api.stratz.com/graphql"

MATCH_QUERY: Final = """
query Match($id: Long!) {
  match(id: $id) {
    id
    didRadiantWin
    durationSeconds
    startDateTime
    players {
      steamAccountId
      heroId
      isRadiant
      isVictory
      position
      lane
      kills
      deaths
      assists
      steamAccount { id name }
    }
  }
}
"""

PLAYER_HISTORY_QUERY: Final = """
query PlayerHistory($id: Long!, $take: Int!) {
  player(steamAccountId: $id) {
    steamAccount { id name }
    matchCount
    winCount
    matches(request: { take: $take, orderBy: DESC }) {
      id
      didRadiantWin
      durationSeconds
      startDateTime
      players(steamAccountId: $id) {
        steamAccountId
        heroId
        isRadiant
        isVictory
        position
        lane
        kills
        deaths
        assists
        goldPerMinute
        experiencePerMinute
        numLastHits
      }
    }
  }
}
"""

HERO_CONSTANTS_QUERY: Final = """
query HeroConstants {
  constants { heroes { id displayName } }
}
"""


class StratzClient:
    """Fetch only the STRATZ fields required by the deterministic analysis."""

    def __init__(self, transport: JsonTransport, api_token: SecretStr) -> None:
        self._transport = transport
        self._api_token = api_token

    async def get_match(self, match_id: int) -> Match:
        raw = await self._query(MATCH_QUERY, {"id": match_id})
        try:
            response = MatchResponse.model_validate(raw)
        except ValidationError as exc:
            raise StratzError("STRATZ match response did not match the expected schema") from exc
        self._raise_graphql_errors(response.errors)
        if response.data is None or response.data.match is None:
            raise InsufficientDataError(f"STRATZ has no public data for match {match_id}")
        return response.data.match

    async def get_player_history(self, account_id: int, take: int) -> PlayerHistory:
        raw = await self._query(PLAYER_HISTORY_QUERY, {"id": account_id, "take": take})
        try:
            response = PlayerHistoryResponse.model_validate(raw)
        except ValidationError as exc:
            detail = exc.errors(include_input=False)[0]
            location = ".".join(str(part) for part in detail["loc"])
            raise StratzError(
                f"STRATZ player {account_id} has unsupported data at {location}: "
                f"{detail['type']}"
            ) from exc
        self._raise_graphql_errors(response.errors)
        if response.data is None or response.data.player is None:
            raise InsufficientDataError(f"STRATZ has no public profile for player {account_id}")
        return response.data.player

    async def get_hero_constants(self) -> tuple[HeroConstant, ...]:
        raw = await self._query(HERO_CONSTANTS_QUERY, {})
        try:
            response = ConstantsResponse.model_validate(raw)
        except ValidationError as exc:
            raise StratzError(
                "STRATZ constants response did not match the expected schema"
            ) from exc
        self._raise_graphql_errors(response.errors)
        if response.data is None:
            raise InsufficientDataError("STRATZ hero constants are unavailable")
        return response.data.constants.heroes

    async def _query(
        self,
        query: str,
        variables: Mapping[str, JsonValue],
    ) -> JsonValue:
        token = self._api_token.get_secret_value().strip()
        if not token:
            raise StratzError("STRATZ_API_TOKEN is empty")
        headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
            "Content-Type": "application/json",
            "Origin": "https://api.stratz.com",
            "Referer": "https://api.stratz.com/graphiql",
        }
        payload: dict[str, JsonValue] = {
            "query": query,
            "variables": dict(variables),
        }
        return await self._transport.post_json(
            STRATZ_GRAPHQL_URL,
            headers=headers,
            payload=payload,
        )

    @staticmethod
    def _raise_graphql_errors(errors: tuple[GraphQLErrorItem, ...]) -> None:
        if errors:
            messages = "; ".join(error.message for error in errors)
            raise StratzError(f"STRATZ GraphQL error: {messages}")

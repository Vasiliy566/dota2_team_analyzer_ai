import json
from collections.abc import Mapping
from pathlib import Path
from typing import Final

import pytest
from pydantic import JsonValue, SecretStr, TypeAdapter

from dota2_team_analyzer.analysis import build_team_report
from dota2_team_analyzer.models import PlayerHistory, PlayerHistoryResponse, SteamAccount, TeamSide
from dota2_team_analyzer.service import TeamAnalysisService
from dota2_team_analyzer.stratz import StratzClient

FIXTURE: Final = Path(__file__).parent / "fixtures" / "match_8963782534.json"
RADIANT_IDS: Final = (108180993, 125093019, 1549509888, 375022950, 113303995)


class FixtureTransport:
    def __init__(self, payload: JsonValue) -> None:
        self._payload = payload

    async def post_json(
        self,
        url: str,
        *,
        headers: Mapping[str, str],
        payload: Mapping[str, JsonValue],
    ) -> JsonValue:
        del url, headers, payload
        return self._payload


@pytest.mark.asyncio
async def test_match_contract_resolves_requested_radiant_five() -> None:
    raw: JsonValue = TypeAdapter(JsonValue).validate_python(
        json.loads(FIXTURE.read_text(encoding="utf-8"))
    )
    client = StratzClient(FixtureTransport(raw), SecretStr("test-token"))

    match = await client.get_match(8963782534)

    assert TeamAnalysisService._account_ids_for_side(match, TeamSide.RADIANT) == RADIANT_IDS
    assert match.did_radiant_win is False
    positions = [player.position.number for player in match.players[:5] if player.position]
    assert positions == [2, 1, 3, 4, 5]


@pytest.mark.asyncio
async def test_source_match_is_evidence_when_profiles_have_empty_histories() -> None:
    raw: JsonValue = TypeAdapter(JsonValue).validate_python(
        json.loads(FIXTURE.read_text(encoding="utf-8"))
    )
    client = StratzClient(FixtureTransport(raw), SecretStr("test-token"))
    match = await client.get_match(8963782534)
    histories = tuple(
        PlayerHistory(
            steam_account=SteamAccount(id=account_id, name=str(account_id)),
            match_count=0,
            win_count=0,
            matches=(),
        )
        for account_id in RADIANT_IDS
    )

    merged = TeamAnalysisService._include_source_match(histories, match, TeamSide.RADIANT)
    report = build_team_report(
        merged,
        {},
        100,
        source_match=match,
        source_side=TeamSide.RADIANT,
    )

    assert report.full_roster_games == 1
    assert report.full_roster_wins == 0
    assert all(player.sampled_matches == 1 for player in report.players)
    assert all(player.role_stability is None for player in report.players)


def test_private_null_match_history_normalizes_to_empty_tuple() -> None:
    response = PlayerHistoryResponse.model_validate(
        {
            "data": {
                "player": {
                    "steamAccount": {"id": 1549509888, "name": "private"},
                    "matchCount": 1,
                    "winCount": 0,
                    "matches": None,
                }
            }
        }
    )

    assert response.data is not None
    assert response.data.player is not None
    assert response.data.player.matches == ()

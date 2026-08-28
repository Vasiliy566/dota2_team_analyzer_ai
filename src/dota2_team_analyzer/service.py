"""Network orchestration for end-to-end team analysis."""

from __future__ import annotations

import asyncio
from collections.abc import Sequence
from typing import Final

from dota2_team_analyzer.analysis import build_team_report
from dota2_team_analyzer.exceptions import AnalyzerError, InsufficientDataError, StratzError
from dota2_team_analyzer.models import (
    HeroConstant,
    Match,
    PlayerHistory,
    PlayerMatch,
    TeamReport,
    TeamSide,
)
from dota2_team_analyzer.stratz import StratzClient

MIN_HISTORY_LIMIT: Final = 20
MAX_HISTORY_LIMIT: Final = 100
MIN_TEAM_SIZE: Final = 2
MAX_TEAM_SIZE: Final = 5


class TeamAnalysisService:
    """Resolve a roster, fetch bounded histories, then build a deterministic report."""

    def __init__(self, client: StratzClient, request_timeout_seconds: float) -> None:
        self._client = client
        self._request_timeout_seconds = request_timeout_seconds

    async def analyze_match(
        self,
        match_id: int,
        side: TeamSide,
        history_limit: int,
    ) -> TeamReport:
        self._validate_history_limit(history_limit)
        match = await self._client.get_match(match_id)
        account_ids = self._account_ids_for_side(match, side)
        histories, hero_names = await self._fetch_inputs(account_ids, history_limit)
        histories = self._include_source_match(histories, match, side)
        return build_team_report(
            histories,
            hero_names,
            history_limit,
            source_match=match,
            source_side=side,
        )

    async def analyze_players(
        self,
        account_ids: Sequence[int],
        history_limit: int,
    ) -> TeamReport:
        self._validate_history_limit(history_limit)
        unique_ids = tuple(dict.fromkeys(account_ids))
        if len(unique_ids) != len(account_ids):
            raise InsufficientDataError("Player IDs must be unique")
        if not MIN_TEAM_SIZE <= len(unique_ids) <= MAX_TEAM_SIZE:
            raise InsufficientDataError("Provide two to five player IDs")
        histories, hero_names = await self._fetch_inputs(unique_ids, history_limit)
        return build_team_report(histories, hero_names, history_limit)

    async def _fetch_inputs(
        self,
        account_ids: Sequence[int],
        history_limit: int,
    ) -> tuple[tuple[PlayerHistory, ...], dict[int, str]]:
        try:
            async with asyncio.timeout(self._request_timeout_seconds):
                return await self._fetch_inputs_concurrently(account_ids, history_limit)
        except TimeoutError as exc:
            raise StratzError("Timed out while fetching STRATZ team data") from exc

    async def _fetch_inputs_concurrently(
        self,
        account_ids: Sequence[int],
        history_limit: int,
    ) -> tuple[tuple[PlayerHistory, ...], dict[int, str]]:
        captured_error: AnalyzerError | None = None
        try:
            async with asyncio.TaskGroup() as task_group:
                history_tasks = tuple(
                    task_group.create_task(
                        self._client.get_player_history(account_id, history_limit)
                    )
                    for account_id in account_ids
                )
                hero_task: asyncio.Task[tuple[HeroConstant, ...]] = task_group.create_task(
                    self._client.get_hero_constants()
                )
        except* AnalyzerError as error_group:
            first_error = error_group.exceptions[0]
            if isinstance(first_error, AnalyzerError):
                captured_error = first_error
        if captured_error is not None:
            raise captured_error
        histories = tuple(task.result() for task in history_tasks)
        hero_names = {
            hero.id: hero.display_name
            for hero in hero_task.result()
        }
        return histories, hero_names

    @staticmethod
    def _account_ids_for_side(match: Match, side: TeamSide) -> tuple[int, ...]:
        is_radiant = side is TeamSide.RADIANT
        account_ids = tuple(
            player.steam_account_id
            for player in match.players
            if player.is_radiant == is_radiant
        )
        if len(account_ids) != MAX_TEAM_SIZE:
            raise InsufficientDataError(
                f"Expected five public player IDs on {side.value}, found {len(account_ids)}"
            )
        return account_ids

    @staticmethod
    def _validate_history_limit(history_limit: int) -> None:
        if not MIN_HISTORY_LIMIT <= history_limit <= MAX_HISTORY_LIMIT:
            raise InsufficientDataError(
                f"History limit must be between {MIN_HISTORY_LIMIT} and {MAX_HISTORY_LIMIT}"
            )

    @staticmethod
    def _include_source_match(
        histories: Sequence[PlayerHistory],
        match: Match,
        side: TeamSide,
    ) -> tuple[PlayerHistory, ...]:
        is_radiant = side is TeamSide.RADIANT
        source_players = {
            player.steam_account_id: player
            for player in match.players
            if player.is_radiant == is_radiant
        }
        merged = []
        for history in histories:
            if any(item.id == match.id for item in history.matches):
                merged.append(history)
                continue
            account_id = history.steam_account.id
            player = source_players.get(account_id)
            if player is None:
                raise InsufficientDataError(
                    f"Player {account_id} is missing from source match {match.id}"
                )
            source_observation = PlayerMatch(
                id=match.id,
                did_radiant_win=match.did_radiant_win,
                duration_seconds=match.duration_seconds,
                start_date_time=match.start_date_time,
                players=(player,),
            )
            merged.append(
                PlayerHistory(
                    steam_account=history.steam_account,
                    match_count=history.match_count,
                    win_count=history.win_count,
                    matches=(source_observation, *history.matches),
                )
            )
        return tuple(merged)

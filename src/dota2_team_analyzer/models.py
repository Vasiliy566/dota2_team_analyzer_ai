"""Typed STRATZ boundaries and public analysis models."""

from __future__ import annotations

from datetime import datetime
from enum import IntEnum, StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, field_validator
from pydantic.alias_generators import to_camel


class ApiModel(BaseModel):
    """Common configuration for GraphQL objects returned in camelCase."""

    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        extra="ignore",
        frozen=True,
    )


class ReportModel(BaseModel):
    """Immutable JSON-serializable public report model."""

    model_config = ConfigDict(frozen=True)


class TeamSide(StrEnum):
    RADIANT = "radiant"
    DIRE = "dire"


class OutputFormat(StrEnum):
    MARKDOWN = "markdown"
    JSON = "json"


class Position(IntEnum):
    CARRY = 1
    MID = 2
    OFFLANE = 3
    SOFT_SUPPORT = 4
    HARD_SUPPORT = 5


class StratzPosition(StrEnum):
    POSITION_1 = "POSITION_1"
    POSITION_2 = "POSITION_2"
    POSITION_3 = "POSITION_3"
    POSITION_4 = "POSITION_4"
    POSITION_5 = "POSITION_5"

    @property
    def number(self) -> Position:
        return Position(int(self.value.rsplit("_", maxsplit=1)[1]))


class GraphQLErrorItem(ApiModel):
    message: str


class SteamAccount(ApiModel):
    id: int
    name: str | None = None


class MatchPlayer(ApiModel):
    steam_account_id: int
    hero_id: int
    is_radiant: bool
    is_victory: bool
    position: StratzPosition | None = None
    lane: str | None = None
    kills: int = 0
    deaths: int = 0
    assists: int = 0
    gold_per_minute: int | None = None
    experience_per_minute: int | None = None
    num_last_hits: int | None = None
    steam_account: SteamAccount | None = None


Players = Annotated[tuple[MatchPlayer, ...], Field(min_length=1)]


class Match(ApiModel):
    id: int
    did_radiant_win: bool
    duration_seconds: int
    start_date_time: int
    players: Players


class MatchData(ApiModel):
    match: Match | None = None


class MatchResponse(ApiModel):
    data: MatchData | None = None
    errors: tuple[GraphQLErrorItem, ...] = ()


class PlayerMatch(ApiModel):
    id: int
    did_radiant_win: bool
    duration_seconds: int
    start_date_time: int
    players: Players

    @property
    def observation(self) -> MatchPlayer:
        return self.players[0]


class PlayerHistory(ApiModel):
    steam_account: SteamAccount
    match_count: int
    win_count: int
    matches: tuple[PlayerMatch, ...]

    @field_validator("matches", mode="before")
    @classmethod
    def normalize_private_history(cls, value: object) -> object:
        """STRATZ uses both ``[]`` and ``null`` for an unavailable match history."""
        return () if value is None else value


class PlayerHistoryData(ApiModel):
    player: PlayerHistory | None = None


class PlayerHistoryResponse(ApiModel):
    data: PlayerHistoryData | None = None
    errors: tuple[GraphQLErrorItem, ...] = ()


class HeroConstant(ApiModel):
    id: int
    display_name: str


class Constants(ApiModel):
    heroes: tuple[HeroConstant, ...]


class ConstantsData(ApiModel):
    constants: Constants


class ConstantsResponse(ApiModel):
    data: ConstantsData | None = None
    errors: tuple[GraphQLErrorItem, ...] = ()


class HeroUsage(ReportModel):
    hero_id: int
    hero_name: str
    games: int
    wins: int
    win_rate: float


class PositionUsage(ReportModel):
    position: Position
    games: int
    share: float


class PlayerSummary(ReportModel):
    account_id: int
    name: str
    lifetime_matches: int
    lifetime_win_rate: float
    sampled_matches: int
    sampled_wins: int
    sampled_win_rate: float
    average_kda: float
    primary_position: Position | None
    role_stability: float | None
    positions: tuple[PositionUsage, ...]
    top_heroes: tuple[HeroUsage, ...]


class SourcePlayer(ReportModel):
    account_id: int
    name: str
    hero_id: int
    hero_name: str
    position: Position | None
    lane: str | None
    kills: int
    deaths: int
    assists: int


class SourceMatch(ReportModel):
    match_id: int
    side: TeamSide
    won: bool
    started_at: datetime
    duration_minutes: float
    players: tuple[SourcePlayer, ...]


class PairSummary(ReportModel):
    player_a: int
    player_b: int
    name_a: str
    name_b: str
    games_together: int
    wins_together: int
    win_rate: float | None


class GroupSummary(ReportModel):
    member_ids: tuple[int, ...]
    member_names: tuple[str, ...]
    games_together: int
    wins_together: int
    win_rate: float | None


class LanePairSummary(ReportModel):
    lane: str
    core_id: int
    support_id: int
    core_name: str
    support_name: str
    games_together: int
    wins_together: int
    win_rate: float | None


class HeroOverlap(ReportModel):
    hero_id: int
    hero_name: str
    player_ids: tuple[int, ...]
    player_names: tuple[str, ...]
    sampled_games: int


class TeamReport(ReportModel):
    generated_at: datetime
    history_limit: int
    source_match: SourceMatch | None
    players: tuple[PlayerSummary, ...]
    pairs: tuple[PairSummary, ...]
    groups: tuple[GroupSummary, ...]
    lane_pairs: tuple[LanePairSummary, ...]
    hero_overlaps: tuple[HeroOverlap, ...]
    full_roster_games: int
    full_roster_wins: int
    full_roster_win_rate: float | None
    pair_coverage: float
    median_pair_games: float
    cohesion_label: str
    role_conflicts: tuple[str, ...]
    evidence_notes: tuple[str, ...]

"""Deterministic team metrics derived from recent STRATZ match histories."""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from itertools import combinations
from statistics import median
from typing import Final

from dota2_team_analyzer.exceptions import InsufficientDataError
from dota2_team_analyzer.models import (
    GroupSummary,
    HeroOverlap,
    HeroUsage,
    LanePairSummary,
    Match,
    MatchPlayer,
    PairSummary,
    PlayerHistory,
    PlayerSummary,
    Position,
    PositionUsage,
    SourceMatch,
    SourcePlayer,
    StratzPosition,
    TeamReport,
    TeamSide,
)

MIN_TEAM_SIZE: Final = 2
MAX_TEAM_SIZE: Final = 5
FULL_STACK_SIZE: Final = 5
TOP_HERO_COUNT: Final = 5
MIN_INTERPRETABLE_SAMPLE: Final = 3


def build_team_report(
    histories: Sequence[PlayerHistory],
    hero_names: Mapping[int, str],
    history_limit: int,
    *,
    source_match: Match | None = None,
    source_side: TeamSide | None = None,
) -> TeamReport:
    """Build a report without making network calls or inventing missing evidence."""
    if not MIN_TEAM_SIZE <= len(histories) <= MAX_TEAM_SIZE:
        raise InsufficientDataError("Team analysis requires two to five unique players")
    account_ids = tuple(history.steam_account.id for history in histories)
    if len(set(account_ids)) != len(account_ids):
        raise InsufficientDataError("Player IDs must be unique")
    if (source_match is None) != (source_side is None):
        raise InsufficientDataError("Source match and side must be provided together")

    names = {
        history.steam_account.id: history.steam_account.name or str(history.steam_account.id)
        for history in histories
    }
    match_maps = {
        history.steam_account.id: _match_map(history)
        for history in histories
    }
    player_summaries = tuple(
        _summarize_player(history, hero_names)
        for history in histories
    )
    pair_summaries = _summarize_pairs(account_ids, names, match_maps)
    groups = _summarize_groups(account_ids, names, match_maps)
    lane_pairs = _summarize_lane_pairs(account_ids, names, match_maps)
    hero_overlaps = _summarize_hero_overlaps(histories, hero_names, names)
    full_ids, full_wins = _shared_team_record(account_ids, match_maps)
    pair_games = tuple(pair.games_together for pair in pair_summaries)
    primary_positions = {
        player.account_id: player.primary_position
        for player in player_summaries
        if player.primary_position is not None
        and sum(position.games for position in player.positions) >= MIN_INTERPRETABLE_SAMPLE
    }

    return TeamReport(
        generated_at=datetime.now(UTC),
        history_limit=history_limit,
        source_match=_build_source_match(source_match, source_side, hero_names),
        players=player_summaries,
        pairs=pair_summaries,
        groups=groups,
        lane_pairs=lane_pairs,
        hero_overlaps=hero_overlaps,
        full_roster_games=len(full_ids),
        full_roster_wins=full_wins,
        full_roster_win_rate=_rate(full_wins, len(full_ids)),
        pair_coverage=_rate(sum(games > 0 for games in pair_games), len(pair_games)) or 0.0,
        median_pair_games=float(median(pair_games)) if pair_games else 0.0,
        cohesion_label=_cohesion_label(len(full_ids), pair_games, len(account_ids)),
        role_conflicts=_role_conflicts(primary_positions, names),
        evidence_notes=(
            f"Каждая история ограничена последними {history_limit} матчами игрока.",
            *(
                ("Исходный матч включён в выборку, даже если история профиля закрыта.",)
                if source_match is not None
                else ()
            ),
            "Совместными считаются только матчи, где игроки были на одной стороне.",
            "Пересечения — нижняя оценка: общий матч может не попасть в окно одного из игроков.",
            "Проценты без достаточной выборки показаны как наблюдение, а не прогноз.",
        ),
    )


def _match_map(history: PlayerHistory) -> dict[int, MatchPlayer]:
    return {match.id: match.observation for match in history.matches}


def _summarize_player(
    history: PlayerHistory,
    hero_names: Mapping[int, str],
) -> PlayerSummary:
    observations = tuple(match.observation for match in history.matches)
    sampled_wins = sum(observation.is_victory for observation in observations)
    position_counts = Counter(
        observation.position.number
        for observation in observations
        if observation.position is not None
    )
    hero_counts: Counter[int] = Counter(observation.hero_id for observation in observations)
    hero_wins: Counter[int] = Counter(
        observation.hero_id for observation in observations if observation.is_victory
    )
    known_positions = sum(position_counts.values())
    primary_position = position_counts.most_common(1)[0][0] if position_counts else None
    kda_values = tuple(
        (observation.kills + observation.assists) / max(observation.deaths, 1)
        for observation in observations
    )
    top_heroes = tuple(
        HeroUsage(
            hero_id=hero_id,
            hero_name=hero_names.get(hero_id, f"Hero #{hero_id}"),
            games=games,
            wins=hero_wins[hero_id],
            win_rate=_rate(hero_wins[hero_id], games) or 0.0,
        )
        for hero_id, games in hero_counts.most_common(TOP_HERO_COUNT)
    )
    positions = tuple(
        PositionUsage(
            position=position,
            games=games,
            share=_rate(games, known_positions) or 0.0,
        )
        for position, games in position_counts.most_common()
    )
    return PlayerSummary(
        account_id=history.steam_account.id,
        name=history.steam_account.name or str(history.steam_account.id),
        lifetime_matches=history.match_count,
        lifetime_win_rate=_rate(history.win_count, history.match_count) or 0.0,
        sampled_matches=len(observations),
        sampled_wins=sampled_wins,
        sampled_win_rate=_rate(sampled_wins, len(observations)) or 0.0,
        average_kda=round(sum(kda_values) / len(kda_values), 2) if kda_values else 0.0,
        primary_position=primary_position,
        role_stability=_rate(position_counts[primary_position], known_positions)
        if primary_position is not None and known_positions >= MIN_INTERPRETABLE_SAMPLE
        else None,
        positions=positions,
        top_heroes=top_heroes,
    )


def _summarize_pairs(
    account_ids: Sequence[int],
    names: Mapping[int, str],
    match_maps: Mapping[int, Mapping[int, MatchPlayer]],
) -> tuple[PairSummary, ...]:
    pairs = []
    for player_a, player_b in combinations(account_ids, 2):
        match_ids, wins = _shared_team_record((player_a, player_b), match_maps)
        pairs.append(
            PairSummary(
                player_a=player_a,
                player_b=player_b,
                name_a=names[player_a],
                name_b=names[player_b],
                games_together=len(match_ids),
                wins_together=wins,
                win_rate=_rate(wins, len(match_ids)),
            )
        )
    return tuple(sorted(pairs, key=lambda pair: (-pair.games_together, pair.name_a, pair.name_b)))


def _summarize_groups(
    account_ids: Sequence[int],
    names: Mapping[int, str],
    match_maps: Mapping[int, Mapping[int, MatchPlayer]],
) -> tuple[GroupSummary, ...]:
    groups = []
    for size in range(3, len(account_ids) + 1):
        for members in combinations(account_ids, size):
            match_ids, wins = _shared_team_record(members, match_maps)
            if match_ids:
                groups.append(
                    GroupSummary(
                        member_ids=members,
                        member_names=tuple(names[member] for member in members),
                        games_together=len(match_ids),
                        wins_together=wins,
                        win_rate=_rate(wins, len(match_ids)),
                    )
                )
    return tuple(
        sorted(
            groups,
            key=lambda group: (-len(group.member_ids), -group.games_together, group.member_names),
        )
    )


def _shared_team_record(
    members: Sequence[int],
    match_maps: Mapping[int, Mapping[int, MatchPlayer]],
) -> tuple[tuple[int, ...], int]:
    common_ids = set(match_maps[members[0]])
    for member in members[1:]:
        common_ids.intersection_update(match_maps[member])
    teammate_ids = tuple(
        match_id
        for match_id in sorted(common_ids, reverse=True)
        if len({match_maps[member][match_id].is_radiant for member in members}) == 1
    )
    wins = sum(match_maps[members[0]][match_id].is_victory for match_id in teammate_ids)
    return teammate_ids, wins


def _summarize_lane_pairs(
    account_ids: Sequence[int],
    names: Mapping[int, str],
    match_maps: Mapping[int, Mapping[int, MatchPlayer]],
) -> tuple[LanePairSummary, ...]:
    records: dict[tuple[str, int, int], list[bool]] = defaultdict(list)
    for player_a, player_b in combinations(account_ids, 2):
        match_ids, _ = _shared_team_record((player_a, player_b), match_maps)
        for match_id in match_ids:
            first = match_maps[player_a][match_id]
            second = match_maps[player_b][match_id]
            if first.position is None or second.position is None:
                continue
            positions = {first.position.number, second.position.number}
            if positions == {Position.CARRY, Position.HARD_SUPPORT}:
                core, support = _order_lane_players(player_a, first, player_b, second)
                records[("safe", core, support)].append(first.is_victory)
            elif positions == {Position.OFFLANE, Position.SOFT_SUPPORT}:
                core, support = _order_lane_players(player_a, first, player_b, second)
                records[("off", core, support)].append(first.is_victory)
    summaries = tuple(
        LanePairSummary(
            lane=lane,
            core_id=core,
            support_id=support,
            core_name=names[core],
            support_name=names[support],
            games_together=len(outcomes),
            wins_together=sum(outcomes),
            win_rate=_rate(sum(outcomes), len(outcomes)),
        )
        for (lane, core, support), outcomes in records.items()
    )
    return tuple(sorted(summaries, key=lambda item: (-item.games_together, item.lane)))


def _order_lane_players(
    player_a: int,
    first: MatchPlayer,
    player_b: int,
    second: MatchPlayer,
) -> tuple[int, int]:
    if first.position in {StratzPosition.POSITION_1, StratzPosition.POSITION_3}:
        return player_a, player_b
    return player_b, player_a


def _summarize_hero_overlaps(
    histories: Sequence[PlayerHistory],
    hero_names: Mapping[int, str],
    names: Mapping[int, str],
) -> tuple[HeroOverlap, ...]:
    usage: dict[int, Counter[int]] = defaultdict(Counter)
    for history in histories:
        account_id = history.steam_account.id
        for match in history.matches:
            usage[match.observation.hero_id][account_id] += 1
    overlaps = tuple(
        HeroOverlap(
            hero_id=hero_id,
            hero_name=hero_names.get(hero_id, f"Hero #{hero_id}"),
            player_ids=tuple(player_counts),
            player_names=tuple(names[player_id] for player_id in player_counts),
            sampled_games=sum(player_counts.values()),
        )
        for hero_id, player_counts in usage.items()
        if len(player_counts) >= 2
    )
    return tuple(sorted(overlaps, key=lambda item: (-len(item.player_ids), -item.sampled_games)))


def _build_source_match(
    match: Match | None,
    side: TeamSide | None,
    hero_names: Mapping[int, str],
) -> SourceMatch | None:
    if match is None or side is None:
        return None
    is_radiant = side is TeamSide.RADIANT
    players = tuple(
        SourcePlayer(
            account_id=player.steam_account_id,
            name=(player.steam_account.name if player.steam_account else None)
            or str(player.steam_account_id),
            hero_id=player.hero_id,
            hero_name=hero_names.get(player.hero_id, f"Hero #{player.hero_id}"),
            position=player.position.number if player.position is not None else None,
            lane=player.lane,
            kills=player.kills,
            deaths=player.deaths,
            assists=player.assists,
        )
        for player in sorted(
            (item for item in match.players if item.is_radiant == is_radiant),
            key=lambda item: (
                item.position.number
                if item.position is not None
                else Position.HARD_SUPPORT
            ),
        )
    )
    return SourceMatch(
        match_id=match.id,
        side=side,
        won=match.did_radiant_win == is_radiant,
        started_at=datetime.fromtimestamp(match.start_date_time, tz=UTC),
        duration_minutes=round(match.duration_seconds / 60, 1),
        players=players,
    )


def _cohesion_label(full_stack_games: int, pair_games: Sequence[int], team_size: int) -> str:
    middle = float(median(pair_games)) if pair_games else 0.0
    if team_size == FULL_STACK_SIZE and full_stack_games >= 10:
        return "устойчивая сыгранная пятёрка"
    if team_size == FULL_STACK_SIZE and full_stack_games >= 3:
        return "пятёрка с подтверждённым совместным опытом"
    if team_size == FULL_STACK_SIZE and full_stack_games >= 1:
        return "пятёрка уже собиралась, но выборка мала"
    if middle >= 10:
        return "сильное знакомое ядро, полная пятёрка не подтверждена"
    if middle >= 3:
        return "частично сыгранное ядро"
    return "мало подтверждённых совместных игр"


def _role_conflicts(
    primary_positions: Mapping[int, Position],
    names: Mapping[int, str],
) -> tuple[str, ...]:
    by_position: dict[Position, list[int]] = defaultdict(list)
    for player_id, position in primary_positions.items():
        by_position[position].append(player_id)
    return tuple(
        f"Позиция {position.value}: {', '.join(names[player_id] for player_id in player_ids)}"
        for position, player_ids in sorted(by_position.items())
        if len(player_ids) > 1
    )


def _rate(numerator: int, denominator: int) -> float | None:
    if denominator == 0:
        return None
    return round(numerator / denominator, 4)

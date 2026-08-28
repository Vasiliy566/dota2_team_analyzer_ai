from dota2_team_analyzer.analysis import build_team_report
from dota2_team_analyzer.models import (
    MatchPlayer,
    PlayerHistory,
    PlayerMatch,
    SteamAccount,
    StratzPosition,
)
from dota2_team_analyzer.render import render_markdown


def _observation(
    account_id: int,
    *,
    radiant: bool,
    victory: bool,
    position: StratzPosition,
    hero_id: int,
) -> MatchPlayer:
    return MatchPlayer(
        steam_account_id=account_id,
        hero_id=hero_id,
        is_radiant=radiant,
        is_victory=victory,
        position=position,
        kills=5,
        deaths=2,
        assists=8,
    )


def _history(
    account_id: int,
    name: str,
    position: StratzPosition,
    *,
    opposite_in_third: bool = False,
) -> PlayerHistory:
    matches = (
        PlayerMatch(
            id=100,
            did_radiant_win=True,
            duration_seconds=1800,
            start_date_time=1,
            players=(
                _observation(
                    account_id,
                    radiant=True,
                    victory=True,
                    position=position,
                    hero_id=1,
                ),
            ),
        ),
        PlayerMatch(
            id=99,
            did_radiant_win=False,
            duration_seconds=1800,
            start_date_time=1,
            players=(
                _observation(
                    account_id,
                    radiant=False,
                    victory=True,
                    position=position,
                    hero_id=2,
                ),
            ),
        ),
        PlayerMatch(
            id=98,
            did_radiant_win=True,
            duration_seconds=1800,
            start_date_time=1,
            players=(
                _observation(
                    account_id,
                    radiant=not opposite_in_third,
                    victory=not opposite_in_third,
                    position=position,
                    hero_id=1,
                ),
            ),
        ),
    )
    return PlayerHistory(
        steam_account=SteamAccount(id=account_id, name=name),
        match_count=100,
        win_count=55,
        matches=matches,
    )


def test_shared_matches_exclude_opponents_and_find_lane_pair() -> None:
    histories = (
        _history(1, "Carry", StratzPosition.POSITION_1),
        _history(2, "Support", StratzPosition.POSITION_5, opposite_in_third=True),
    )

    report = build_team_report(histories, {1: "Anti-Mage", 2: "Axe"}, 100)

    assert report.pairs[0].games_together == 2
    assert report.pairs[0].wins_together == 2
    assert report.full_roster_games == 2
    assert report.lane_pairs[0].games_together == 2
    assert report.lane_pairs[0].lane == "safe"


def test_five_stack_and_markdown_keep_sample_evidence() -> None:
    histories = tuple(
        _history(account_id, f"P{account_id}", StratzPosition(f"POSITION_{account_id}"))
        for account_id in range(1, 6)
    )

    report = build_team_report(histories, {1: "Anti-Mage", 2: "Axe"}, 100)
    markdown = render_markdown(report)

    assert report.full_roster_games == 3
    assert report.full_roster_wins == 3
    assert report.cohesion_label == "пятёрка с подтверждённым совместным опытом"
    assert "нижняя оценка" in markdown
    assert "Впятером в пересечении: **3** игры" in markdown

"""Human-readable Markdown rendering for chat and terminal use."""

from __future__ import annotations

from collections.abc import Iterable
from types import MappingProxyType
from typing import Final

from dota2_team_analyzer.models import PlayerSummary, Position, TeamReport

POSITION_LABELS: Final = MappingProxyType(
    {
        Position.CARRY: "1 carry",
        Position.MID: "2 mid",
        Position.OFFLANE: "3 offlane",
        Position.SOFT_SUPPORT: "4 support",
        Position.HARD_SUPPORT: "5 hard support",
    }
)


def render_markdown(report: TeamReport) -> str:
    """Render evidence first and deterministic interpretation second."""
    sections = ["# Анализ команды Dota 2", _render_scope(report)]
    if report.source_match is not None:
        sections.append(_render_source_match(report))
    sections.extend(
        [
            _render_cohesion(report),
            _render_pairs(report),
            _render_roles(report.players, report.role_conflicts),
            _render_lane_pairs(report),
            _render_groups(report),
            _render_hero_overlaps(report),
            _render_conclusions(report),
            _render_notes(report.evidence_notes),
        ]
    )
    return "\n\n".join(section for section in sections if section).rstrip() + "\n"


def _render_scope(report: TeamReport) -> str:
    generated = report.generated_at.strftime("%Y-%m-%d %H:%M UTC")
    return (
        f"Срез: до **{report.history_limit}** последних матчей каждого игрока · "
        f"сформирован {generated}."
    )


def _render_source_match(report: TeamReport) -> str:
    match = report.source_match
    if match is None:
        return ""
    result = "победа" if match.won else "поражение"
    rows = [
        "| Поз. | Игрок | Steam32 | Герой | K/D/A | Линия |",
        "|---:|---|---:|---|---:|---|",
    ]
    for player in match.players:
        position = POSITION_LABELS[player.position] if player.position is not None else "—"
        rows.append(
            f"| {_cell(position)} | {_cell(player.name)} | {player.account_id} | "
            f"{_cell(player.hero_name)} | {player.kills}/{player.deaths}/{player.assists} | "
            f"{_cell(player.lane or '—')} |"
        )
    header = (
        f"## Исходный матч {match.match_id}\n\n"
        f"Сторона: **{match.side.value}**, результат: **{result}**, "
        f"длительность: {match.duration_minutes:.1f} мин."
    )
    return header + "\n\n" + "\n".join(rows)


def _render_cohesion(report: TeamReport) -> str:
    stack_rate = _percent(report.full_roster_win_rate)
    roster_label = "Впятером" if len(report.players) == 5 else f"Составом из {len(report.players)}"
    return (
        "## Сыгранность\n\n"
        f"Оценка: **{report.cohesion_label}**. "
        f"{roster_label} в пересечении: **{report.full_roster_games}** "
        f"{_ru_plural(report.full_roster_games, ('игра', 'игры', 'игр'))}, "
        f"{report.full_roster_wins} "
        f"{_ru_plural(report.full_roster_wins, ('победа', 'победы', 'побед'))} "
        f"({stack_rate}). "
        f"Пары с хотя бы одной общей игрой: **{report.pair_coverage:.0%}**; "
        f"медиана по парам: **{report.median_pair_games:g}** игр."
    )


def _render_pairs(report: TeamReport) -> str:
    rows = [
        "| Пара | Вместе | Победы | WR |",
        "|---|---:|---:|---:|",
    ]
    rows.extend(
        f"| {_cell(pair.name_a)} + {_cell(pair.name_b)} | {pair.games_together} | "
        f"{pair.wins_together} | {_percent(pair.win_rate)} |"
        for pair in report.pairs
    )
    return "## Совместные игры по парам\n\n" + "\n".join(rows)


def _render_roles(
    players: tuple[PlayerSummary, ...],
    conflicts: tuple[str, ...],
) -> str:
    rows = [
        "| Игрок | Частая позиция | Стабильность | Недавняя форма | Топ герои |",
        "|---|---|---:|---:|---|",
    ]
    for player in players:
        position = (
            POSITION_LABELS[player.primary_position]
            if player.primary_position is not None
            else "нет данных"
        )
        heroes = ", ".join(
            f"{hero.hero_name} {hero.games} ({hero.win_rate:.0%})"
            for hero in player.top_heroes[:3]
        )
        rows.append(
            f"| {_cell(player.name)} | {_cell(position)} | {_percent(player.role_stability)} | "
            f"{player.sampled_wins}/{player.sampled_matches} ({player.sampled_win_rate:.0%}) | "
            f"{_cell(heroes or 'нет данных')} |"
        )
    conflict_text = (
        "\n\nКонфликты основных ролей:\n" + "\n".join(f"- {item}" for item in conflicts)
        if conflicts
        else "\n\nКонфликтов по основной позиции в выборке не видно."
    )
    return "## Роли и недавняя форма\n\n" + "\n".join(rows) + conflict_text


def _render_lane_pairs(report: TeamReport) -> str:
    if not report.lane_pairs:
        return "## Лайны\n\nВ выборке не найдено повторяющихся связок 1+5 или 3+4."
    rows = [
        "| Линия | Core + support | Игр | Побед | WR |",
        "|---|---|---:|---:|---:|",
    ]
    rows.extend(
        f"| {pair.lane} | {_cell(pair.core_name)} + {_cell(pair.support_name)} | "
        f"{pair.games_together} | {pair.wins_together} | {_percent(pair.win_rate)} |"
        for pair in report.lane_pairs
    )
    return "## Лайны\n\n" + "\n".join(rows)


def _render_groups(report: TeamReport) -> str:
    relevant = tuple(group for group in report.groups if len(group.member_ids) >= 3)
    if not relevant:
        return "## Тройки и четвёрки\n\nСовместных матчей подгрупп в текущем окне не найдено."
    rows = [
        "| Состав | Размер | Игр | Побед | WR |",
        "|---|---:|---:|---:|---:|",
    ]
    rows.extend(
        f"| {_cell(', '.join(group.member_names))} | {len(group.member_ids)} | "
        f"{group.games_together} | {group.wins_together} | {_percent(group.win_rate)} |"
        for group in relevant[:12]
    )
    return "## Тройки и четвёрки\n\n" + "\n".join(rows)


def _render_hero_overlaps(report: TeamReport) -> str:
    if not report.hero_overlaps:
        return "## Пересечения пулов\n\nЗаметных пересечений героев в выборке нет."
    rows = [
        "| Герой | Игроки | Суммарно игр в выборке |",
        "|---|---|---:|",
    ]
    rows.extend(
        f"| {_cell(overlap.hero_name)} | {_cell(', '.join(overlap.player_names))} | "
        f"{overlap.sampled_games} |"
        for overlap in report.hero_overlaps[:12]
    )
    return "## Пересечения пулов\n\n" + "\n".join(rows)


def _render_conclusions(report: TeamReport) -> str:
    conclusions = [f"Сыгранность: {report.cohesion_label}."]
    if report.role_conflicts:
        conclusions.append(
            "Есть конкуренция за основные роли: " + "; ".join(report.role_conflicts) + "."
        )
    else:
        conclusions.append("Основные позиции распределяются без явного конфликта.")
    reliable_lanes = tuple(pair for pair in report.lane_pairs if pair.games_together >= 3)
    if reliable_lanes:
        best = max(reliable_lanes, key=lambda pair: pair.win_rate or 0.0)
        conclusions.append(
            f"Самая подтверждённая лейн-связка: {best.core_name} + {best.support_name} "
            f"({best.games_together} "
            f"{_ru_plural(best.games_together, ('игра', 'игры', 'игр'))}, "
            f"{_percent(best.win_rate)})."
        )
    else:
        conclusions.append("По лейн-связкам пока нет выборки хотя бы из трёх игр.")
    if report.hero_overlaps:
        overlap = report.hero_overlaps[0]
        conclusions.append(
            f"Главное пересечение пулов: {overlap.hero_name} у "
            f"{', '.join(overlap.player_names)}; это стоит учитывать при распределении героев."
        )
    return "## Вывод\n\n" + "\n".join(f"- {item}" for item in conclusions)


def _render_notes(notes: Iterable[str]) -> str:
    return "## Ограничения данных\n\n" + "\n".join(f"- {note}" for note in notes)


def _percent(value: float | None) -> str:
    return "—" if value is None else f"{value:.0%}"


def _cell(value: str) -> str:
    return value.replace("|", "\\|").replace("\n", " ")


def _ru_plural(value: int, forms: tuple[str, str, str]) -> str:
    remainder_100 = value % 100
    if 11 <= remainder_100 <= 14:
        return forms[2]
    remainder_10 = value % 10
    if remainder_10 == 1:
        return forms[0]
    if 2 <= remainder_10 <= 4:
        return forms[1]
    return forms[2]

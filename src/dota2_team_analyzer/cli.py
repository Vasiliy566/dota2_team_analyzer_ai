"""Command-line entry points for humans, scripts, and coding agents."""

from __future__ import annotations

import asyncio
from collections.abc import Coroutine
from pathlib import Path
from typing import Annotated

import typer
from curl_cffi.requests import AsyncSession, Response
from pydantic import ValidationError

from dota2_team_analyzer.exceptions import AnalyzerError, ConfigurationError
from dota2_team_analyzer.models import OutputFormat, TeamReport, TeamSide
from dota2_team_analyzer.render import render_markdown
from dota2_team_analyzer.service import TeamAnalysisService
from dota2_team_analyzer.settings import Settings
from dota2_team_analyzer.stratz import StratzClient
from dota2_team_analyzer.transport import CurlCffiTransport

app = typer.Typer(
    help="Analyze a Dota 2 team from a STRATZ match or two-to-five Steam32 IDs.",
    no_args_is_help=True,
)


@app.command("match")
def analyze_match(
    match_id: Annotated[int, typer.Argument(help="Public Dota 2 match ID")],
    side: Annotated[
        TeamSide,
        typer.Option("--side", help="Which five-player side to analyze"),
    ],
    history_limit: Annotated[
        int | None,
        typer.Option("--history-limit", help="Recent STRATZ matches per player (20-100)"),
    ] = None,
    output_format: Annotated[
        OutputFormat,
        typer.Option("--format", help="Report format"),
    ] = OutputFormat.MARKDOWN,
    output: Annotated[
        Path | None,
        typer.Option("--output", "-o", help="Write report to a file instead of stdout"),
    ] = None,
    env_file: Annotated[
        Path,
        typer.Option("--env-file", help="File containing STRATZ_API_TOKEN"),
    ] = Path(".env"),
) -> None:
    """Resolve five IDs from a match side and analyze their shared history."""
    settings = _load_settings(env_file)
    limit = settings.stratz_history_limit if history_limit is None else history_limit
    report = _run(
        _analyze_match(settings, match_id=match_id, side=side, history_limit=limit)
    )
    _emit(report, output_format, output)


@app.command("players")
def analyze_players(
    account_ids: Annotated[
        list[int],
        typer.Argument(help="Two to five Steam32 account IDs"),
    ],
    history_limit: Annotated[
        int | None,
        typer.Option("--history-limit", help="Recent STRATZ matches per player (20-100)"),
    ] = None,
    output_format: Annotated[
        OutputFormat,
        typer.Option("--format", help="Report format"),
    ] = OutputFormat.MARKDOWN,
    output: Annotated[
        Path | None,
        typer.Option("--output", "-o", help="Write report to a file instead of stdout"),
    ] = None,
    env_file: Annotated[
        Path,
        typer.Option("--env-file", help="File containing STRATZ_API_TOKEN"),
    ] = Path(".env"),
) -> None:
    """Analyze an explicitly supplied partial or full roster."""
    settings = _load_settings(env_file)
    limit = settings.stratz_history_limit if history_limit is None else history_limit
    report = _run(_analyze_players(settings, account_ids=account_ids, history_limit=limit))
    _emit(report, output_format, output)


async def _analyze_match(
    settings: Settings,
    *,
    match_id: int,
    side: TeamSide,
    history_limit: int,
) -> TeamReport:
    async with AsyncSession(impersonate="chrome131", max_clients=6) as session:
        service = _build_service(settings, session)
        return await service.analyze_match(match_id, side, history_limit)


async def _analyze_players(
    settings: Settings,
    *,
    account_ids: list[int],
    history_limit: int,
) -> TeamReport:
    async with AsyncSession(impersonate="chrome131", max_clients=6) as session:
        service = _build_service(settings, session)
        return await service.analyze_players(account_ids, history_limit)


def _build_service(
    settings: Settings,
    session: AsyncSession[Response],
) -> TeamAnalysisService:
    transport = CurlCffiTransport(
        session,
        connect_timeout_seconds=settings.stratz_connect_timeout_seconds,
        read_timeout_seconds=settings.stratz_read_timeout_seconds,
    )
    client = StratzClient(transport, settings.stratz_api_token)
    total_timeout = settings.stratz_connect_timeout_seconds + settings.stratz_read_timeout_seconds
    return TeamAnalysisService(client, request_timeout_seconds=total_timeout)


def _load_settings(env_file: Path) -> Settings:
    try:
        return Settings(  # type: ignore[call-arg]  # pydantic-settings supports _env_file
            _env_file=env_file
        )
    except ValidationError as exc:
        error = ConfigurationError(
            f"Invalid configuration in {env_file}: STRATZ_API_TOKEN is required"
        )
        typer.echo(f"Ошибка: {error}", err=True)
        raise typer.Exit(code=2) from exc


def _run(awaitable: Coroutine[object, object, TeamReport]) -> TeamReport:
    try:
        return asyncio.run(awaitable)
    except AnalyzerError as exc:
        typer.echo(f"Ошибка: {exc}", err=True)
        raise typer.Exit(code=1) from exc


def _emit(report: TeamReport, output_format: OutputFormat, output: Path | None) -> None:
    text = (
        report.model_dump_json(indent=2)
        if output_format is OutputFormat.JSON
        else render_markdown(report)
    )
    if output is None:
        typer.echo(text)
        return
    try:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(text + ("" if text.endswith("\n") else "\n"), encoding="utf-8")
    except OSError as exc:
        typer.echo(f"Ошибка записи {output}: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(f"Отчёт сохранён: {output}", err=True)

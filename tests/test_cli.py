from pathlib import Path

from typer.testing import CliRunner

from dota2_team_analyzer.cli import app


def test_missing_env_file_fails_without_traceback(tmp_path: Path) -> None:
    missing_env = tmp_path / "missing.env"
    runner = CliRunner()

    result = runner.invoke(
        app,
        ["players", "1", "2", "--env-file", str(missing_env)],
    )

    assert result.exit_code == 2
    assert "STRATZ_API_TOKEN is required" in result.stderr
    assert "Traceback" not in result.stderr

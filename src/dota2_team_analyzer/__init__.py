"""Dota 2 five-player team analysis powered by STRATZ."""

from dota2_team_analyzer.models import TeamReport
from dota2_team_analyzer.service import TeamAnalysisService

__all__ = ["TeamAnalysisService", "TeamReport"]

"""Domain errors exposed by the analyzer."""


class AnalyzerError(RuntimeError):
    """Base error for expected analyzer failures."""


class ConfigurationError(AnalyzerError):
    """Required local configuration is missing or invalid."""


class StratzError(AnalyzerError):
    """STRATZ could not provide a valid response."""


class InsufficientDataError(AnalyzerError):
    """The requested team cannot be analyzed from available public data."""

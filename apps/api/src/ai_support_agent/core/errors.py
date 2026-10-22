"""Expected operational failures safe to expose through the API."""


class SupportError(RuntimeError):
    """A known application failure with a safe, actionable message."""


class ConfigurationError(SupportError):
    """A required local dependency or credential is unavailable."""


class RetrievalError(SupportError):
    """The local knowledge index cannot answer a query."""


class ModelError(SupportError):
    """Live inference timed out or returned an invalid response."""

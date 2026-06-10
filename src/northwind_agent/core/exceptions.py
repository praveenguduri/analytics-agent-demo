"""Application exception hierarchy."""


class NorthwindAgentError(Exception):
    """Base application exception."""


class NotImplementedModuleError(NorthwindAgentError):
    """Raised when a skeleton module is invoked."""


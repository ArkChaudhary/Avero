class AveroError(Exception):
    """Base exception for application errors."""


class ConfigurationError(AveroError):
    """Raised when application configuration is invalid."""


class DataValidationError(AveroError):
    """Raised when input data fails validation."""


class ResourceNotFoundError(AveroError):
    """Raised when a requested resource does not exist."""


class OperationError(AveroError):
    """Raised when an application operation fails."""
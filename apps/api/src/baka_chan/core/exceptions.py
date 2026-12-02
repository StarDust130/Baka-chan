class ApplicationError(Exception):
    """A failure with a public-safe message and a stable machine-readable code."""

    code = "application_error"
    message = "The operation failed"

    def __init__(self) -> None:
        super().__init__(self.message)


class DependencyUnavailable(ApplicationError):
    code = "service_unavailable"
    message = "A required dependency is unavailable"


class DatabaseUnavailable(DependencyUnavailable):
    message = "Database is unavailable or needs migrations"


class EmbeddingUnavailable(DependencyUnavailable):
    message = "Knowledge embeddings are unavailable"


class OperationTimedOut(ApplicationError):
    code = "operation_timeout"
    message = "The operation timed out"

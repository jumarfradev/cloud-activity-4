"""Domain-level exceptions.

These belong to the *domain* and therefore know nothing about FastAPI: they are
plain Python exceptions that merely carry the HTTP status code that best
describes them. ``app.main`` registers a single handler that turns any
``DomainError`` into the corresponding HTTP response. This keeps the domain and
controllers completely decoupled from the web framework (hexagonal architecture:
the core never imports the adapters).
"""


class DomainError(Exception):
    """Base class for expected, business-level errors."""

    status_code: int = 400

    def __init__(self, detail: str) -> None:
        self.detail = detail
        super().__init__(detail)


class BadRequestError(DomainError):
    status_code = 400


class UnauthorizedError(DomainError):
    status_code = 401


class ForbiddenError(DomainError):
    status_code = 403


class NotFoundError(DomainError):
    status_code = 404


class ConflictError(DomainError):
    status_code = 409


class UnsupportedMediaTypeError(DomainError):
    status_code = 415

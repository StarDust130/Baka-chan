from collections.abc import Mapping
from pathlib import Path
from traceback import extract_tb

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel
from sqlalchemy.exc import DBAPIError, InterfaceError, OperationalError, SQLAlchemyError
from sqlalchemy.exc import TimeoutError as PoolTimeout
from starlette.exceptions import HTTPException
from starlette.middleware.base import RequestResponseEndpoint
from starlette.responses import JSONResponse, Response

from baka_chan.core.exceptions import (
    DependencyUnavailable,
    OperationTimedOut,
)


class ValidationIssue(BaseModel):
    location: list[str | int]
    type: str


class ErrorDetail(BaseModel):
    code: str
    message: str
    request_id: str
    issues: list[ValidationIssue] | None = None


class ErrorResponse(BaseModel):
    error: ErrorDetail


def error_response(
    request: Request,
    status: int,
    code: str,
    message: str,
    *,
    issues: list[ValidationIssue] | None = None,
    headers: Mapping[str, str] | None = None,
) -> JSONResponse:
    error = ErrorDetail(
        code=code, message=message, request_id=request.state.request_id, issues=issues
    )
    return JSONResponse(
        ErrorResponse(error=error).model_dump(exclude_none=True),
        status,
        headers=headers,
    )


async def http_error(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, HTTPException)
    code = {
        401: "unauthenticated",
        403: "forbidden",
        404: "not_found",
        405: "method_not_allowed",
        409: "revision_conflict",
        429: "rate_limited",
        503: "service_unavailable",
    }.get(exc.status_code, "http_error")
    return error_response(
        request, exc.status_code, code, str(exc.detail), headers=exc.headers
    )


async def validation_error(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)
    issues = [
        ValidationIssue(location=list(item["loc"]), type=item["type"])
        for item in exc.errors()
    ]
    return error_response(
        request, 422, "invalid_request", "Request validation failed", issues=issues
    )


async def handle_failures(
    request: Request, call_next: RequestResponseEndpoint
) -> Response:
    try:
        return await call_next(request)
    except DependencyUnavailable as exc:
        return error_response(request, 503, exc.code, exc.message)
    except OperationTimedOut as exc:
        return error_response(request, 504, exc.code, exc.message)
    except SQLAlchemyError as exc:
        logger = request.app.state.logger.bind(component="database")
        sqlstate = (
            getattr(exc.orig, "sqlstate", None) if isinstance(exc, DBAPIError) else None
        )
        logger.error(
            "database.operation_failed",
            error_type=type(exc).__name__,
            sqlstate=sqlstate,
        )
        if sqlstate in {"57014", "55P03"}:
            timeout = OperationTimedOut()
            return error_response(request, 504, timeout.code, timeout.message)
        if isinstance(exc, (OperationalError, InterfaceError, PoolTimeout)):
            unavailable = DependencyUnavailable()
            return error_response(request, 503, unavailable.code, unavailable.message)
        return error_response(
            request, 500, "internal_error", "An unexpected error occurred"
        )
    except TimeoutError:
        timeout = OperationTimedOut()
        return error_response(request, 504, timeout.code, timeout.message)
    except Exception as exc:
        frame = extract_tb(exc.__traceback__)[-1]
        request.app.state.logger.error(
            "application.unexpected_error",
            component="api",
            error_type=type(exc).__name__,
            source=f"{Path(frame.filename).name}:{frame.lineno}",
        )
        return error_response(
            request, 500, "internal_error", "An unexpected error occurred"
        )

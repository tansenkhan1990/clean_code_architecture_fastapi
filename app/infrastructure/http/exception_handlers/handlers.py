"""One place where errors become safe JSON responses."""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.domain.shared.errors import Error
from app.infrastructure.http.exception_handlers.mapping import (
    ApplicationException,
    error_body,
    status_for_error,
)

logger = logging.getLogger(__name__)


def _request_id(request: Request) -> str:
    return getattr(request.state, "request_id", "unknown")


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApplicationException)
    async def _application(request: Request, exc: ApplicationException) -> JSONResponse:
        _count_auth_failure(request, exc.error)
        return JSONResponse(
            status_code=status_for_error(exc.error),
            content=error_body(exc.error),
        )

    @app.exception_handler(RequestValidationError)
    async def _validation(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        errors = [
            {
                "location": list(error.get("loc", ())),
                "message": error.get("msg", "Invalid input"),
                "type": error.get("type", "value_error"),
            }
            for error in exc.errors()
        ]
        return JSONResponse(
            status_code=422,
            content=error_body(
                Error(
                    type="validation_error",
                    message="Request validation failed",
                    details={"errors": errors},
                )
            ),
        )

    @app.exception_handler(StarletteHTTPException)
    async def _http(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        error_type = "not_found" if exc.status_code == 404 else "http_error"
        message = (
            "Resource not found"
            if exc.status_code == 404
            else str(exc.detail)
            if exc.status_code < 500
            else "Internal server error"
        )
        return JSONResponse(
            status_code=exc.status_code,
            content=error_body(Error(type=error_type, message=message)),
            headers=getattr(exc, "headers", None),
        )

    @app.exception_handler(Exception)
    async def _unexpected(request: Request, exc: Exception) -> JSONResponse:
        logger.error(
            "unhandled_exception",
            extra={
                "request_id": _request_id(request),
                "method": request.method,
                "path": request.url.path,
                "error_type": type(exc).__name__,
            },
            exc_info=exc,
        )
        return JSONResponse(
            status_code=500,
            content=error_body(
                Error(
                    type="internal_error",
                    message="An unexpected error occurred",
                )
            ),
        )


def _count_auth_failure(request: Request, error: Error) -> None:
    if error.type not in {"unauthorized", "invalid_credentials", "forbidden"}:
        return

    metrics = getattr(request.app.state, "metrics", None)

    if metrics is not None:
        metrics.auth_failure(error.type)

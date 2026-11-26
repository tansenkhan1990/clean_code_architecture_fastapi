"""Render controller outcomes through FastAPI's response_model pipeline."""

from __future__ import annotations

from fastapi import Response
from pydantic import BaseModel

from app.infrastructure.http.controllers.common import HttpOutcome

RouteBody = BaseModel | Response


def respond(outcome: HttpOutcome, response: Response) -> RouteBody:
    """Set dynamic status/headers but return the model, never JSON by hand."""
    response.status_code = outcome.status_code

    if outcome.headers:
        response.headers.update(outcome.headers)

    if outcome.body is None:
        return Response(status_code=outcome.status_code)

    return outcome.body

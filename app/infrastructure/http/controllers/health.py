"""Liveness and readiness translation."""

from __future__ import annotations

from typing import TYPE_CHECKING

from app.infrastructure.http.controllers.common import HttpOutcome
from app.infrastructure.http.schemas.models import (
    CheckResultResponse,
    HealthResponse,
    ReadyResponse,
)

if TYPE_CHECKING:
    from app.infrastructure.http.context import HttpContainer


def health() -> HttpOutcome:
    return HttpOutcome(200, HealthResponse(status="ok"))


async def ready(container: HttpContainer) -> HttpOutcome:
    results = await container.check_readiness()
    ready_now = all(result.ready for result in results if result.critical)
    body = ReadyResponse(
        status="ready" if ready_now else "not_ready",
        checks=[
            CheckResultResponse(
                name=result.name,
                ready=result.ready,
                critical=result.critical,
            )
            for result in results
        ],
    )
    return HttpOutcome(200 if ready_now else 503, body)

"""Operational endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Response

from app.infrastructure.http.controllers import health as controller
from app.infrastructure.http.dependencies.providers import ContainerDep
from app.infrastructure.http.routers.common import RouteBody, respond
from app.infrastructure.http.schemas.models import HealthResponse, ReadyResponse
from app.infrastructure.observability.metrics import CONTENT_TYPE

router = APIRouter(tags=["operations"])


@router.get("/health", response_model=HealthResponse, summary="Liveness")
async def health(response: Response) -> RouteBody:
    return respond(controller.health(), response)


@router.get(
    "/ready",
    response_model=ReadyResponse,
    responses={503: {"model": ReadyResponse, "description": "Not ready"}},
    summary="Readiness of configured dependencies",
)
async def ready(container: ContainerDep, response: Response) -> RouteBody:
    return respond(await controller.ready(container), response)


@router.get(
    "/metrics",
    include_in_schema=False,
    response_class=Response,
)
async def metrics(container: ContainerDep) -> Response:
    return Response(
        content=container.metrics.render(),
        media_type=CONTENT_TYPE,
        headers={"Cache-Control": "no-store"},
    )

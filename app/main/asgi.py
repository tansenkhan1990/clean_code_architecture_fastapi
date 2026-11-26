"""ASGI application factory output for `uvicorn app.main.asgi:app`."""

from __future__ import annotations

from app.infrastructure.config.settings import load_settings
from app.infrastructure.http.app import create_http_app
from app.main.container import build_container
from app.main.lifespan import build_lifespan

settings = load_settings()
container = build_container(settings)
app = create_http_app(container, build_lifespan(container))

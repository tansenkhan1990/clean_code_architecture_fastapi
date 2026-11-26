"""Process entrypoint: load config, wire the app, serve HTTP."""

from __future__ import annotations

import logging

import uvicorn

from app.infrastructure.config.settings import (
    ConfigurationError,
    load_settings,
)
from app.infrastructure.http.app import create_http_app
from app.infrastructure.observability.logging import configure_logging
from app.main.container import build_container
from app.main.lifespan import build_lifespan

logger = logging.getLogger(__name__)


def main() -> None:
    try:
        settings = load_settings()
    except ConfigurationError as exc:
        logging.basicConfig(level=logging.ERROR)
        logging.getLogger(__name__).error("invalid_configuration", exc_info=exc)
        raise SystemExit(1) from exc

    configure_logging(settings.log_level, settings.log_json)
    container = build_container(settings)
    app = create_http_app(container, build_lifespan(container))

    if settings.uses_development_secret:
        logger.warning(
            "development_jwt_secret_in_use",
            extra={"environment": settings.node_env},
        )

    uvicorn.run(
        app,
        host="0.0.0.0",
        port=settings.port,
        log_config=None,
        access_log=False,
    )


if __name__ == "__main__":
    main()

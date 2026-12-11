import gc
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
import uvicorn
from dishka import make_async_container
from dishka.integrations.fastapi import setup_dishka as setup_fastapi_dishka
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.api.auth.middleware import AuthMiddleware
from src.api.auth.router import router as auth_router
from src.api.exc.handler import register_all
from src.api.health.router import router as health_router
from src.api.map_routes.router import router as map_routes_router
from src.api.metrics.router import router as metrics_router
from src.api.router import router
from src.api.sandbox.router import router as sandbox_router
from src.api.sandbox.service import SandboxService
from src.config import cfg
from src.core.auth import AuthService
from src.core.config.exc import ConfigIncompleteError
from src.core.db.db import Session
from src.core.db.repositories.access import AccessRepository
from src.core.di import (
    AlgorithmProvider,
    DbProvider,
    DgisProvider,
    EngineersProvider,
    GeocodingProvider,
    PlanningProvider,
    PlansProvider,
    ReportsProvider,
    RequestsProvider,
    RoutingProvider,
    S3Provider,
    TravelMatrixProvider,
)
from src.core.external_api import ExternalApiHttp, ExternalApiStore
from src.core.logging import setup_logging
from src.core.metrics import PrometheusMiddleware
from src.core.middleware import RequestLoggingMiddleware
from src.core.tracing import setup_tracing, shutdown_tracing

log = logging.getLogger(__name__)

container = make_async_container(
    DbProvider(),
    S3Provider(),
    GeocodingProvider(),
    RoutingProvider(),
    DgisProvider(),
    TravelMatrixProvider(),
    AlgorithmProvider(),
    PlanningProvider(),
    PlansProvider(),
    RequestsProvider(),
    ReportsProvider(),
    EngineersProvider(),
)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    setup_logging(cfg.logging.level)
    if missing := cfg.missing_required():
        log.critical(
            "service.config_incomplete",
            extra={"missing_settings": missing},
        )
        raise ConfigIncompleteError(context={"missing_settings": missing})
    setup_tracing(app)
    gc.collect()
    gc.freeze()
    try:
        async with httpx.AsyncClient(
            base_url=cfg.dgis.base_url, timeout=cfg.dgis.timeout_seconds
        ) as map_session:
            app.state.map_http = ExternalApiHttp(map_session, ExternalApiStore(Session))
            yield
    finally:
        shutdown_tracing()
        await container.close()


app = FastAPI(
    title=cfg.service.name,
    version=cfg.service.version,
    lifespan=lifespan,
)
app.state.auth = AuthService(AccessRepository(Session))
app.state.sandbox = SandboxService(Session)

setup_fastapi_dishka(app=app, container=container)

app.add_middleware(
    CORSMiddleware,
    allow_origins=cfg.cors.origins,
    allow_methods=["*"],
    allow_headers=["*"],
    allow_credentials=True,
)

app.add_middleware(PrometheusMiddleware)
app.add_middleware(RequestLoggingMiddleware)
app.add_middleware(AuthMiddleware, service=app.state.auth)

app.include_router(health_router)
app.include_router(metrics_router)
app.include_router(router)
app.include_router(auth_router)
app.include_router(sandbox_router)
app.include_router(map_routes_router)
register_all(app)


@app.get("/", include_in_schema=False)
async def ping() -> dict[str, str]:
    return {"ping": "pong"}


def main() -> None:
    uvicorn.run(
        "src.main:app",
        host="0.0.0.0",
        port=cfg.service.port,
        log_config=None,
        workers=cfg.service.workers,
    )


if __name__ == "__main__":
    main()

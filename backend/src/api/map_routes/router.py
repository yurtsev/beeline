import json

import httpx
from fastapi import APIRouter, HTTPException, Request
from starlette.responses import Response

from src.api.map_routes.schemas import MapSettings
from src.config import cfg
from src.core.external_api import ExternalApiHttp

router = APIRouter(tags=["map"])


@router.get("/api/map/config")
async def map_settings() -> MapSettings:
    # Только публичный MapGL-ключ; серверные пулы сюда никогда не попадают.
    keys = cfg.map.available_keys()
    return MapSettings(api_key=keys[0] if keys else "", api_keys=keys)


@router.post("/dgis-routing/{path:path}")
async def geometry(path: str, request: Request) -> Response:
    if path not in {"routing/7.0.0/global", "public_transport/2.0"}:
        raise HTTPException(404, "Маршрут не найден")
    # Не превращаем сервер в произвольный прокси и не принимаем неограниченное тело.
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > 65536:
            raise HTTPException(413, "Слишком большой запрос маршрута")
    try:
        payload = json.loads(body)
    except ValueError as exc:
        raise HTTPException(422, "Некорректный JSON") from exc
    if not isinstance(payload, dict):
        raise HTTPException(422, "Ожидается объект маршрута")
    transport: ExternalApiHttp = request.app.state.map_http
    try:
        result = await transport.post(
            f"/{path}",
            payload=payload,
            provider="dgis-routing",
            keys=cfg.dgis.routing_api_keys or [*cfg.dgis.api_keys, cfg.dgis.api_key],
            credential="query",
        )
    except httpx.HTTPError as exc:
        raise HTTPException(502, "Сервис маршрутов недоступен") from exc
    if result.status_code != 200:
        status = 429 if result.status_code in {401, 403, 429} else 502
        raise HTTPException(
            status,
            "Нет доступного ключа маршрутов" if status == 429 else "Сервис маршрутов недоступен",
        )
    return Response(
        result.content,
        media_type="application/json",
        headers={"Cache-Control": "private, no-store"},
    )

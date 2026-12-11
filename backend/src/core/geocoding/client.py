import httpx

from src.config import cfg
from src.core.external_api import ExternalApiHttp, ExternalApiStore


class GeocodingClient:
    """Тонкая обёртка над HTTP-сессией геокодера."""

    def __init__(self, session: httpx.AsyncClient, store: ExternalApiStore | None = None) -> None:
        self._session = session
        self._http = ExternalApiHttp(session, store)

    def get(self) -> httpx.AsyncClient:
        return self._session

    async def suggest(self, payload: dict) -> httpx.Response:
        return await self._http.post(
            "/suggestions/api/4_1/rs/suggest/address",
            payload=payload,
            provider="dadata",
            keys=[*cfg.geocoding.api_keys, cfg.geocoding.api_key],
            credential="token",
        )

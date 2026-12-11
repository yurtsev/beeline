import httpx

from src.core.external_api import ExternalApiHttp, ExternalApiStore


class RoutingClient:
    """Тонкая обёртка над HTTP-сессией провайдера маршрутизации."""

    def __init__(self, session: httpx.AsyncClient, store: ExternalApiStore | None = None) -> None:
        self._session = session
        self._http = ExternalApiHttp(session, store)

    def get(self) -> httpx.AsyncClient:
        return self._session

    async def table(self, url: str) -> httpx.Response:
        return await self._http.get(url, {"annotations": "duration,distance"})

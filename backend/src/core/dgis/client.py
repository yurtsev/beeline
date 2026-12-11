import httpx

from src.config import cfg
from src.core.external_api import ExternalApiHttp, ExternalApiStore


class DgisClient:
    """Держит выделенную HTTP-сессию 2ГИС."""

    def __init__(self, session: httpx.AsyncClient, store: ExternalApiStore | None = None) -> None:
        self._session = session
        self._http = ExternalApiHttp(session, store)

    def get(self) -> httpx.AsyncClient:
        return self._session

    async def matrix(self, payload: dict) -> httpx.Response:
        return await self._http.post(
            "/get_dist_matrix",
            payload=payload,
            provider="dgis-matrix",
            keys=[*cfg.dgis.api_keys, cfg.dgis.api_key],
            credential="query",
            params={"version": cfg.dgis.api_version},
        )

import asyncio
import hashlib
import json
import math
from contextvars import ContextVar, Token
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from types import TracebackType
from typing import Literal, TypeGuard
from weakref import WeakValueDictionary

import httpx

from src.config import cfg
from src.core.db.repositories.external_api import ExternalApiStore


class ExternalApiBudgetExceededError(RuntimeError):
    pass


class ExternalApiBudget:
    """Лимит фактических HTTP-вызовов административной операции, общий для её задач."""

    _current: ContextVar[ExternalApiBudget | None] = ContextVar("external_api_budget", default=None)

    def __init__(self, maximum: int) -> None:
        if maximum < 0:
            raise ValueError("Лимит вызовов не может быть отрицательным")
        self.maximum = maximum
        self.calls: dict[str, int] = {}
        self.failures: dict[str, int] = {}
        self._token: Token | None = None
        self._pacing = asyncio.Lock()
        self._last_request_at: float | None = None

    def __enter__(self) -> ExternalApiBudget:
        self._token = self._current.set(self)
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        if self._token is not None:
            self._current.reset(self._token)

    @classmethod
    def consume(cls, provider: str) -> None:
        budget = cls._current.get()
        if budget is None:
            return
        if sum(budget.calls.values()) >= budget.maximum:
            raise ExternalApiBudgetExceededError(
                "Достигнут лимит новых вызовов API; сохранённые ответы останутся в кэше"
            )
        budget.calls[provider] = budget.calls.get(provider, 0) + 1

    @classmethod
    async def before_request(cls, provider: str) -> None:
        budget = cls._current.get()
        if budget is None:
            return
        # Подготовка не должна слать параллельные всплески публичным сервисам.
        async with budget._pacing:
            loop = asyncio.get_running_loop()
            if budget._last_request_at is not None:
                await asyncio.sleep(max(0, budget._last_request_at + 1 - loop.time()))
            cls.consume(provider)
            budget._last_request_at = loop.time()

    @classmethod
    def record_response(cls, provider: str, response: httpx.Response) -> None:
        budget = cls._current.get()
        if budget is not None and response.status_code >= 400:
            key = f"{provider}:HTTP_{response.status_code}"
            budget.failures[key] = budget.failures.get(key, 0) + 1


class ExternalApiHttp:
    """Ограниченный failover ключей и кэш успешных JSON-ответов без секретов в ключе."""

    def __init__(self, session: httpx.AsyncClient, store: ExternalApiStore | None = None) -> None:
        self._session = session
        self._store = store
        self._locks: WeakValueDictionary[str, asyncio.Lock] = WeakValueDictionary()

    async def get(self, url: str, params: dict[str, str]) -> httpx.Response:
        key = self.cache_key(str(self._session.base_url), url, {}, params)
        if self._store:
            cached = await self._store.cached(key)
            if cached is not None:
                return httpx.Response(200, json=cached, request=httpx.Request("GET", url))
        await ExternalApiBudget.before_request("osrm")
        response = await self._session.get(url, params=params)
        ExternalApiBudget.record_response("osrm", response)
        await self._save_response(key, response)
        return response

    async def post(
        self,
        url: str,
        *,
        payload: dict,
        provider: str,
        keys: list[str],
        credential: Literal["token", "query"],
        params: dict[str, str] | None = None,
    ) -> httpx.Response:
        cache_key = self.cache_key(str(self._session.base_url), url, payload, params)
        if self._store:
            cached = await self._store.cached(cache_key)
            if cached is not None:
                return httpx.Response(200, json=cached, request=httpx.Request("POST", url))
        lock = self._locks.setdefault(cache_key, asyncio.Lock())
        async with lock:
            return await self._post_locked(
                url, payload, provider, keys, credential, params, cache_key
            )

    async def _post_locked(
        self,
        url: str,
        payload: dict,
        provider: str,
        keys: list[str],
        credential: Literal["token", "query"],
        params: dict[str, str] | None,
        cache_key: str,
    ) -> httpx.Response:
        if self._store:
            cached = await self._store.cached(cache_key)
            if cached is not None:
                return httpx.Response(200, json=cached, request=httpx.Request("POST", url))
        last: httpx.Response | None = None
        for key in dict.fromkeys(item.strip() for item in keys if item.strip()):
            key_id = hashlib.sha256(f"{provider}:{key}".encode()).hexdigest()
            if self._store and not await self._store.available(key_id):
                continue
            query = dict(params or {})
            headers: dict[str, str] = {}
            if credential == "token":
                headers["Authorization"] = f"Token {key}"
            else:
                query["key"] = key
            await ExternalApiBudget.before_request(provider)
            last = await self._session.post(url, json=payload, params=query, headers=headers)
            ExternalApiBudget.record_response(provider, last)
            failure = self._key_failure(last)
            if failure is None:
                await self._save_response(cache_key, last)
                return last
            if last.status_code == 200:
                # Некоторые API сообщают лимит в meta.code при HTTP 200.
                last = httpx.Response(
                    failure,
                    json={"detail": "Ключ внешнего API недоступен"},
                    request=httpx.Request("POST", url),
                )
            if self._store:
                seconds = self.retry_after(last.headers.get("retry-after"))
                if failure in {401, 403}:
                    seconds = max(seconds, 86400)
                await self._store.suspend(key_id, seconds)
        result = (
            last
            if last is not None
            else httpx.Response(
                429, json={"detail": "Нет доступных ключей API"}, request=httpx.Request("POST", url)
            )
        )
        if self._store is not None:
            result.extensions["key_pool_exhausted"] = True
        return result

    @staticmethod
    def _key_failure(response: httpx.Response) -> int | None:
        if response.status_code in {401, 403, 429}:
            return response.status_code
        if response.status_code != 200:
            return None
        try:
            body = response.json()
        except ValueError:
            return None
        if not isinstance(body, dict):
            return None
        meta = body.get("meta")
        code = meta.get("code") if isinstance(meta, dict) else None
        return code if isinstance(code, int) and code in {401, 403, 429} else None

    async def _save_response(self, key: str, response: httpx.Response) -> None:
        if self._store is None or response.status_code != 200:
            return
        if len(response.content) > cfg.external_api.max_response_bytes:
            return
        try:
            payload = response.json()
        except ValueError:
            return
        if self._is_success(payload):
            await self._store.save(key, payload)

    @staticmethod
    def _is_success(payload: object) -> TypeGuard[dict | list]:
        if isinstance(payload, list):
            return True
        if not isinstance(payload, dict) or payload.get("error"):
            return False
        if "status" in payload and payload["status"] not in ("OK", "ok", "success"):
            return False
        if "code" in payload and payload["code"] != "Ok":
            return False
        meta = payload.get("meta")
        return not (
            isinstance(meta, dict) and isinstance(meta.get("code"), int) and meta["code"] >= 400
        )

    @staticmethod
    def cache_key(base: str, url: str, payload: dict, params: dict | None) -> str:
        encoded = json.dumps([base, url, payload, params], sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(encoded.encode()).hexdigest()

    @staticmethod
    def retry_after(value: str | None) -> float:
        fallback = cfg.external_api.key_cooldown_seconds
        if value is None:
            return float(fallback)
        try:
            seconds = float(value)
        except ValueError:
            try:
                seconds = (parsedate_to_datetime(value) - datetime.now(UTC)).total_seconds()
            except TypeError, ValueError, OverflowError:
                return float(fallback)
        if not math.isfinite(seconds):
            return float(fallback)
        return min(max(seconds, 1), 86400)

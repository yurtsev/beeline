import unittest
from unittest.mock import patch

import httpx
from fastapi import FastAPI
from src.api.map_routes.router import router
from src.config import cfg


class MapConfigHttpTest(unittest.IsolatedAsyncioTestCase):
    async def test_returns_only_public_mapgl_key(self) -> None:
        app = FastAPI()
        app.include_router(router)
        with (
            patch.object(cfg.map, "api_key", "test-only-public-map-key"),
            patch.object(cfg.map, "api_keys", []),
            patch.object(cfg.dgis, "api_keys", ["test-only-private-routing-key"]),
            patch.object(cfg.geocoding, "api_keys", ["test-only-private-geocoding-key"]),
        ):
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://test"
            ) as client:
                response = await client.get("/api/map/config")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {
                "api_key": "test-only-public-map-key",
                "api_keys": ["test-only-public-map-key"],
            },
        )
        self.assertNotIn("private", response.text)
        schema = app.openapi()["components"]["schemas"]["MapSettings"]
        self.assertEqual(set(schema["properties"]), {"api_key", "api_keys"})
        self.assertEqual(schema["required"], ["api_key"])

    async def test_pool_is_ordered_deduplicated_and_keeps_legacy_fallback(self) -> None:
        app = FastAPI()
        app.include_router(router)
        with (
            patch.object(cfg.map, "api_key", "test-only-legacy"),
            patch.object(
                cfg.map,
                "api_keys",
                [
                    " test-only-first ",
                    "",
                    "test-only-first",
                    "test-only-second",
                ],
            ),
        ):
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://test"
            ) as client:
                response = await client.get("/api/map/config")
        self.assertEqual(
            response.json(),
            {
                "api_key": "test-only-first",
                "api_keys": ["test-only-first", "test-only-second", "test-only-legacy"],
            },
        )

    async def test_empty_configuration_returns_empty_pool(self) -> None:
        app = FastAPI()
        app.include_router(router)
        with (
            patch.object(cfg.map, "api_key", ""),
            patch.object(cfg.map, "api_keys", ["", " "]),
        ):
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://test"
            ) as client:
                response = await client.get("/api/map/config")
        self.assertEqual(response.json(), {"api_key": "", "api_keys": []})

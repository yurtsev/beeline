import unittest
import uuid
from datetime import UTC, datetime

import httpx
from src.admin import DemoAdmin
from src.api.planning.dto import PlanningUploadFile
from src.api.planning.parser import PlanningWorkbookParser
from src.core.auth import PasswordHasher
from src.core.db.enums import RequestTypeBk, Skill, VehicleType
from src.core.examples import ExampleBooks
from src.core.external_api import (
    ExternalApiBudget,
    ExternalApiBudgetExceededError,
    ExternalApiHttp,
    ExternalApiStore,
)
from src.core.workspace import BusinessClock, WorkspaceContext, WorkspaceScope


class DemoAccessTest(unittest.IsolatedAsyncioTestCase):
    def test_password_hash_is_salted_and_verified(self) -> None:
        encoded = PasswordHasher.hash("test-only-long-password")
        self.assertNotEqual(encoded, PasswordHasher.hash("test-only-long-password"))
        self.assertTrue(PasswordHasher.verify("test-only-long-password", encoded))
        self.assertFalse(PasswordHasher.verify("wrong-password", encoded))
        self.assertFalse(PasswordHasher.verify("password", "malformed"))

    def test_simulation_clock_is_scoped_and_uses_moscow(self) -> None:
        context = WorkspaceContext(uuid.uuid4(), uuid.uuid4(), "tester", datetime(2026, 9, 25, 8))
        token = WorkspaceScope.set(context)
        try:
            self.assertEqual(BusinessClock.now(UTC), datetime(2026, 9, 25, 5, tzinfo=UTC))
        finally:
            WorkspaceScope.reset(token)
        self.assertIsNone(WorkspaceScope.current())
        self.assertLess(abs((BusinessClock.now(UTC) - datetime.now(UTC)).total_seconds()), 2)

    def test_three_example_pairs_follow_the_import_contract(self) -> None:
        specs = ExampleBooks.scenarios()
        self.assertEqual(len(specs), 3)
        for spec in specs:
            books = ExampleBooks.build(spec, datetime(2026, 9, 25, 8))
            parsed = [
                PlanningWorkbookParser.parse(
                    PlanningUploadFile(
                        name,
                        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        data,
                    )
                )
                for name, data in books.items()
            ]
            pair = next(iter(PlanningWorkbookParser.build_region_pairs(parsed).values()))
            self.assertEqual(len(pair["requests"].requests), spec.request_count)
            self.assertEqual(len(pair["engineers"].engineers), spec.engineer_count)
            requests, engineers = pair["requests"].requests, pair["engineers"].engineers
            self.assertEqual(len({item.district for item in requests}), 6)
            self.assertEqual({item.vehicle_type for item in engineers}, set(VehicleType))
            self.assertEqual({skill for item in engineers for skill in item.skills}, set(Skill))
            self.assertGreater(len({item.skills for item in engineers}), 3)
            self.assertGreater(len({item.shift_start for item in engineers}), 1)
            self.assertGreater(len({item.start_point_address for item in engineers}), 3)
            self.assertGreater(len({item.window_start for item in requests}), 1)
            self.assertTrue(any(item.is_gigabit for item in requests))
            self.assertEqual(
                {item.type_bk for item in requests},
                set(RequestTypeBk)
                if spec.has_emergency
                else set(RequestTypeBk) - {RequestTypeBk.GLOBAL_PROBLEM},
            )
            # Больше заявок не означает больше уникальных адресов и запросов геокодера.
            self.assertLessEqual(
                len(
                    {item.address for item in requests}
                    | {item.start_point_address for item in engineers}
                ),
                10,
            )

    def test_geometry_warmup_matches_map_payload_for_every_transport(self) -> None:
        points = [(37.6 + index / 1000, 55.75) for index in range(13)]
        for vehicle, transport in (
            (VehicleType.CAR, "driving"),
            (VehicleType.PEDESTRIAN, "walking"),
            (VehicleType.BICYCLE, "bicycle"),
        ):
            requests = DemoAdmin.geometry_requests(vehicle, points)
            self.assertEqual(len(requests), 2)
            self.assertEqual(requests[0][1]["points"][-1], requests[1][1]["points"][0])
            self.assertEqual([len(body["points"]) for _, body in requests], [10, 4])
            for path, body in requests:
                self.assertEqual(path, "/routing/7.0.0/global")
                self.assertEqual(body["transport"], transport)
                self.assertEqual(body["output"], "detailed")
                self.assertEqual(body["locale"], "ru")
                self.assertEqual(body["points"][0]["type"], "stop")
                self.assertEqual(body["points"][1]["type"], "pref")
                self.assertEqual(body["points"][-1]["type"], "stop")
        requests = DemoAdmin.geometry_requests(VehicleType.PUBLIC_TRANSPORT, points[:2])
        self.assertEqual(
            requests,
            [
                (
                    "/public_transport/2.0",
                    {
                        "locale": "ru",
                        "source": {"point": {"lon": points[0][0], "lat": points[0][1]}},
                        "target": {"point": {"lon": points[1][0], "lat": points[1][1]}},
                        "transport": [
                            "bus",
                            "trolleybus",
                            "tram",
                            "metro",
                            "shuttle_bus",
                            "suburban_train",
                            "mcd",
                            "mcc",
                            "light_metro",
                        ],
                    },
                )
            ],
        )
        for vehicle in VehicleType:
            self.assertEqual(DemoAdmin.geometry_requests(vehicle, points[:1]), [])

    async def test_preparation_budget_counts_physical_calls_across_clients(self) -> None:
        calls = 0

        def handler(request: httpx.Request) -> httpx.Response:
            nonlocal calls
            calls += 1
            return httpx.Response(200, json={"status": "OK"})

        class MemoryStore(ExternalApiStore):
            def __init__(self) -> None:
                self.responses: dict[str, dict | list] = {}

            async def cached(self, key: str) -> dict | list | None:
                return self.responses.get(key)

            async def save(self, key: str, payload: dict | list) -> None:
                self.responses[key] = payload

            async def available(self, key: str) -> bool:
                return True

        store = MemoryStore()
        async with httpx.AsyncClient(
            base_url="https://api.test", transport=httpx.MockTransport(handler)
        ) as client:
            # Порт хранилища подменён без сети и БД.
            first = ExternalApiHttp(client, store)
            second = ExternalApiHttp(client, store)
            with ExternalApiBudget(1) as budget:
                for transport in (first, second):
                    response = await transport.post(
                        "/route", payload={}, provider="test", keys=["one"], credential="query"
                    )
                    self.assertEqual(response.status_code, 200)
                with self.assertRaises(ExternalApiBudgetExceededError):
                    await second.get("/uncached", {})
                self.assertEqual(budget.calls, {"test": 1})
            self.assertEqual(calls, 1)
            with ExternalApiBudget(0):
                self.assertEqual(
                    (
                        await second.post(
                            "/route", payload={}, provider="test", keys=["one"], credential="query"
                        )
                    ).status_code,
                    200,
                )
                with self.assertRaises(ExternalApiBudgetExceededError):
                    await first.post(
                        "/new", payload={}, provider="test", keys=["one"], credential="query"
                    )
            # Операции вне административного бюджета не ограничены.
            await second.get("/unlimited", {})
            self.assertEqual(calls, 2)

    async def test_pool_switches_key_on_quota_and_does_not_repeat_exhausted(self) -> None:
        used: list[str] = []

        def handler(request: httpx.Request) -> httpx.Response:
            key = request.url.params["key"]
            used.append(key)
            return httpx.Response(429 if key == "test-key-one" else 200, json={"result": "ok"})

        async with httpx.AsyncClient(
            base_url="https://api.test", transport=httpx.MockTransport(handler)
        ) as client:
            transport = ExternalApiHttp(client)
            result = await transport.post(
                "/route",
                payload={},
                provider="test",
                keys=["test-key-one", "test-key-one", "test-key-two"],
                credential="query",
            )
        self.assertEqual(result.status_code, 200)
        self.assertEqual(used, ["test-key-one", "test-key-two"])

    async def test_all_exhausted_keys_return_bounded_failure(self) -> None:
        calls = 0

        def handler(request: httpx.Request) -> httpx.Response:
            nonlocal calls
            calls += 1
            return httpx.Response(429)

        async with httpx.AsyncClient(
            base_url="https://api.test", transport=httpx.MockTransport(handler)
        ) as client:
            result = await ExternalApiHttp(client).post(
                "/route", payload={}, provider="test", keys=["one", "two"], credential="query"
            )
        self.assertEqual(result.status_code, 429)
        self.assertEqual(calls, 2)

    async def test_invalid_request_does_not_burn_other_keys(self) -> None:
        calls = []

        def handler(request: httpx.Request) -> httpx.Response:
            calls.append(request)
            return httpx.Response(422)

        async with httpx.AsyncClient(
            base_url="https://api.test", transport=httpx.MockTransport(handler)
        ) as client:
            result = await ExternalApiHttp(client).post(
                "/route", payload={}, provider="test", keys=["one", "two"], credential="query"
            )
        self.assertEqual(result.status_code, 422)
        self.assertEqual(len(calls), 1)

    async def test_pool_recognizes_quota_in_successful_http_envelope(self) -> None:
        used = []

        def handler(request: httpx.Request) -> httpx.Response:
            key = request.url.params["key"]
            used.append(key)
            return httpx.Response(
                200, json={"meta": {"code": 429}} if key == "one" else {"result": "ok"}
            )

        async with httpx.AsyncClient(
            base_url="https://api.test", transport=httpx.MockTransport(handler)
        ) as client:
            result = await ExternalApiHttp(client).post(
                "/route", payload={}, provider="test", keys=["one", "two"], credential="query"
            )
        self.assertEqual(result.status_code, 200)
        self.assertEqual(used, ["one", "two"])

    def test_cache_identity_does_not_depend_on_json_key_order(self) -> None:
        self.assertEqual(
            ExternalApiHttp.cache_key("test", "/route", {"a": 1, "b": 2}, None),
            ExternalApiHttp.cache_key("test", "/route", {"b": 2, "a": 1}, None),
        )
        self.assertNotEqual(
            ExternalApiHttp.cache_key("test", "/route", {"a": 1}, None),
            ExternalApiHttp.cache_key("test", "/route", {"a": 2}, None),
        )

    def test_retry_after_is_bounded(self) -> None:
        self.assertEqual(ExternalApiHttp.retry_after("30"), 30)
        self.assertEqual(ExternalApiHttp.retry_after("-1"), 1)
        self.assertEqual(ExternalApiHttp.retry_after("99999999"), 86400)
        self.assertGreater(ExternalApiHttp.retry_after("invalid"), 0)

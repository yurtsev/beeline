import os
import unittest
import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import patch

import httpx
from fastapi import FastAPI
from sqlalchemy import select, update
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from src.api.auth.middleware import AuthMiddleware
from src.api.auth.router import router as auth_router
from src.api.planning.dto import PlanningUploadFile
from src.api.planning.service import PlanningService
from src.api.plans.service import PlanService
from src.api.sandbox.service import SandboxService
from src.config import cfg
from src.core.algorithm import AlgorithmService
from src.core.auth import AuthService, PasswordHasher
from src.core.db.enums import DistributionMode, PlanStrategy, Region, RequestStatus
from src.core.db.isolation import WorkspaceIsolation
from src.core.db.models import DataUpload, Request
from src.core.db.models.access import Account, ExampleTemplate, LoginSession
from src.core.db.repositories.access import AccessRepository
from src.core.db.repositories.sandbox import SandboxRepository
from src.core.db.uow import UnitOfWork
from src.core.examples import ExampleBooks
from src.core.external_api import ExternalApiHttp, ExternalApiStore
from src.core.workspace import WorkspaceContext, WorkspaceScope

from tests.support.planning import FakeGeocoder, FakeMatrixService, FakeStorage


class DemoWorkspaceIntegrationTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        url = os.environ["INTEGRATION_TEST_DATABASE_URL"]
        if make_url(url).database != "integration_test_suite":
            self.fail("Только одноразовая integration_test_suite")
        self.engine = create_async_engine(url)
        self.sessions = async_sessionmaker(self.engine, expire_on_commit=False, autoflush=False)

    async def asyncTearDown(self) -> None:
        await self.engine.dispose()

    async def test_workspace_filters_uuid_reads_and_bulk_updates(self) -> None:
        first, second = uuid.uuid4(), uuid.uuid4()
        ids = []
        for workspace in (first, second):
            async with self.sessions.begin() as session:
                WorkspaceIsolation.install(session.sync_session, workspace)
                item = DataUpload(region=Region.VOSTOK)
                session.add(item)
                await session.flush()
                ids.append(item.id)
        async with self.sessions.begin() as session:
            WorkspaceIsolation.install(session.sync_session, first)
            self.assertIsNone(await session.get(DataUpload, ids[1]))
            self.assertEqual(list((await session.scalars(select(DataUpload.id))).all()), [ids[0]])
            await session.execute(update(DataUpload).values(region=Region.YUGOTSENTR))
        async with self.sessions() as session:
            WorkspaceIsolation.install(session.sync_session, second)
            self.assertEqual((await session.get(DataUpload, ids[1])).region, Region.VOSTOK)
        async with self.sessions() as session:
            WorkspaceIsolation.install(session.sync_session, first)
            session.add(DataUpload(region=Region.VOSTOK, workspace_id=second))
            with self.assertRaises(ValueError):
                await session.flush()

    async def test_example_clone_and_reset_are_isolated_and_use_no_external_io(self) -> None:
        at = datetime(2026, 9, 25, 8)
        source = uuid.uuid4()
        template_slug = f"test-{uuid.uuid4().hex}"
        context = WorkspaceContext(uuid.uuid4(), source, "preparation", at)
        token = WorkspaceScope.set(context)
        storage, matrix = FakeStorage(), FakeMatrixService()
        try:
            async with self.sessions() as session:
                WorkspaceIsolation.install(session.sync_session, source)
                service = PlanningService(
                    UnitOfWork(session), FakeGeocoder(), storage, AlgorithmService(), matrix
                )
                files = [
                    PlanningUploadFile(
                        name,
                        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        data,
                    )
                    for name, data in ExampleBooks.build(ExampleBooks.scenarios()[0], at).items()
                ]
                result = await service.import_initial_data(
                    files, DistributionMode.BALANCED, PlanStrategy.GREEDY
                )
                self.assertEqual(result.status, "success")
                plan_id = result.regions[0].plan_summary.id
                await PlanService(UnitOfWork(session)).approve(plan_id)
                snapshot = await SandboxRepository(session).capture()
        finally:
            WorkspaceScope.reset(token)
        async with self.sessions.begin() as session:
            account = Account(username=uuid.uuid4().hex, password_hash="unused")
            other = Account(username=uuid.uuid4().hex, password_hash="unused")
            session.add_all(
                [
                    account,
                    other,
                    ExampleTemplate(
                        slug=template_slug,
                        title="test",
                        description="test",
                        simulation_at=at,
                        snapshot=snapshot,
                    ),
                ]
            )
        before = (len(storage.uploaded), matrix.calls)
        sandbox = SandboxService(self.sessions)
        workspaces = []
        for user in (account, other):
            token = WorkspaceScope.set(WorkspaceContext(user.id, user.workspace_id, user.username))
            try:
                workspaces.append(uuid.UUID(await sandbox.start(template_slug, None)))
            finally:
                WorkspaceScope.reset(token)
        request_ids = []
        for workspace in workspaces:
            async with self.sessions() as session:
                WorkspaceIsolation.install(session.sync_session, workspace)
                requests = (await session.scalars(select(Request))).all()
                self.assertEqual(len(requests), ExampleBooks.scenarios()[0].request_count)
                request_ids.append({item.id for item in requests})
                current = await PlanService(UnitOfWork(session)).get_current(
                    Region.VOSTOK, at.date()
                )
                self.assertNotEqual(current.id, plan_id)
        self.assertFalse(request_ids[0] & request_ids[1])
        async with self.sessions.begin() as session:
            WorkspaceIsolation.install(session.sync_session, workspaces[0])
            await session.execute(update(Request).values(status=RequestStatus.DONE))
        async with self.sessions() as session:
            WorkspaceIsolation.install(session.sync_session, workspaces[1])
            self.assertTrue(
                all(
                    item.status == RequestStatus.NOT_SENT
                    for item in (await session.scalars(select(Request))).all()
                )
            )
        token = WorkspaceScope.set(
            WorkspaceContext(account.id, workspaces[0], account.username, at)
        )
        try:
            reset = uuid.UUID(await sandbox.start(template_slug, None))
        finally:
            WorkspaceScope.reset(token)
        self.assertNotIn(reset, workspaces)
        self.assertEqual(before, (len(storage.uploaded), matrix.calls))
        async with self.sessions() as session:
            WorkspaceIsolation.install(session.sync_session, reset)
            self.assertTrue(
                all(
                    item.status == RequestStatus.NOT_SENT
                    for item in (await session.scalars(select(Request))).all()
                )
            )

    async def test_all_three_scenarios_compute_and_approve_in_a_frozen_day(self) -> None:
        at = datetime(2026, 9, 25, 8)
        for spec in ExampleBooks.scenarios():
            workspace = uuid.uuid4()
            token = WorkspaceScope.set(WorkspaceContext(uuid.uuid4(), workspace, "preparation", at))
            try:
                async with self.sessions() as session:
                    WorkspaceIsolation.install(session.sync_session, workspace)
                    files = [
                        PlanningUploadFile(
                            name,
                            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                            data,
                        )
                        for name, data in ExampleBooks.build(spec, at).items()
                    ]
                    service = PlanningService(
                        UnitOfWork(session),
                        FakeGeocoder(),
                        FakeStorage(),
                        AlgorithmService(),
                        FakeMatrixService(),
                    )
                    # Здесь проверяется lifecycle трёх наборов, не качество
                    # длительного оптимизационного поиска (оно проверяется отдельно).
                    with (
                        patch.object(cfg.algorithm, "lns_iterations", 2),
                        patch.object(cfg.algorithm, "lns_descent_attempt_budget", 1000),
                    ):
                        result = await service.import_initial_data(
                            files, DistributionMode.BALANCED, PlanStrategy.LNS
                        )
                    self.assertEqual(result.status, "success", spec.slug)
                    summary = result.regions[0].plan_summary
                    self.assertIsNotNone(summary)
                    approved = await PlanService(UnitOfWork(session)).approve(summary.id)
                    self.assertGreater(approved.assigned_requests_count, 0)
                    self.assertEqual(
                        approved.assigned_requests_count + approved.unassigned_requests_count,
                        spec.request_count,
                    )
                    if spec.slug == "overload":
                        self.assertGreater(approved.unassigned_requests_count, 0)
            finally:
                WorkspaceScope.reset(token)

    async def test_login_csrf_logout_expiry_and_foreign_origin(self) -> None:
        username = uuid.uuid4().hex
        password = "test-only-long-password"
        async with self.sessions.begin() as session:
            session.add(Account(username=username, password_hash=PasswordHasher.hash(password)))
        service = AuthService(AccessRepository(self.sessions))
        app = FastAPI()
        app.state.auth = service
        app.add_middleware(AuthMiddleware, service=service)
        app.include_router(auth_router)
        original_enabled, original_secure = cfg.auth.enabled, cfg.auth.secure_cookie
        cfg.auth.enabled, cfg.auth.secure_cookie = True, False
        try:
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://test"
            ) as client:
                self.assertEqual((await client.get("/api/auth/me")).status_code, 401)
                bad = await client.post(
                    "/api/auth/login", json={"username": username, "password": "wrong"}
                )
                self.assertEqual(bad.status_code, 401)
                login = await client.post(
                    "/api/auth/login", json={"username": username, "password": password}
                )
                self.assertEqual(login.status_code, 200)
                self.assertIn("HttpOnly", login.headers["set-cookie"])
                self.assertEqual((await client.get("/api/auth/me")).json()["username"], username)
                self.assertEqual((await client.post("/api/auth/logout")).status_code, 401)
                csrf = client.cookies["planner_csrf"]
                foreign = await client.post(
                    "/api/auth/logout",
                    headers={
                        "Origin": "https://foreign.test",
                        "X-CSRF-Token": csrf,
                    },
                )
                self.assertEqual(foreign.status_code, 403)
                logout = await client.post("/api/auth/logout", headers={"X-CSRF-Token": csrf})
                self.assertEqual(logout.status_code, 204)
                self.assertEqual((await client.get("/api/auth/me")).status_code, 401)
                await client.post(
                    "/api/auth/login", json={"username": username, "password": password}
                )
                async with self.sessions.begin() as session:
                    await session.execute(
                        update(LoginSession).values(
                            expires_at=datetime.now(UTC) - timedelta(seconds=1)
                        )
                    )
                self.assertEqual((await client.get("/api/auth/me")).status_code, 401)
        finally:
            cfg.auth.enabled, cfg.auth.secure_cookie = original_enabled, original_secure

    async def test_cache_and_key_cooldown_are_shared_between_client_instances(self) -> None:
        provider = uuid.uuid4().hex
        seen = []

        def handler(request: httpx.Request) -> httpx.Response:
            seen.append(request.url.params["key"])
            return httpx.Response(
                429 if request.url.params["key"] == "test-key-one" else 200,
                json={"result": "ok"},
                headers={"Retry-After": "60"},
            )

        async with httpx.AsyncClient(
            base_url="https://api.test", transport=httpx.MockTransport(handler)
        ) as client:
            for payload in ({"unique": provider}, {"unique": provider}, {"other": provider}):
                result = await ExternalApiHttp(client, ExternalApiStore(self.sessions)).post(
                    "/route",
                    payload=payload,
                    provider=provider,
                    keys=["test-key-one", "test-key-two"],
                    credential="query",
                )
                self.assertEqual(result.status_code, 200)
        self.assertEqual(seen, ["test-key-one", "test-key-two", "test-key-two"])

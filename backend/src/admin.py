import argparse
import asyncio
import secrets
import string
import uuid
from datetime import datetime
from decimal import Decimal
from pathlib import Path

import httpx
from dishka import Scope
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.planning.dto import PlanningUploadFile
from src.api.planning.service import PlanningService
from src.api.plans.service import PlanService
from src.config import cfg
from src.core.auth import PasswordHasher
from src.core.db.db import Session, engine
from src.core.db.enums import DistributionMode, PlanStrategy, VehicleType
from src.core.db.isolation import WorkspaceIsolation
from src.core.db.models import Engineer, PlanStop, Request
from src.core.db.models.access import Account, ExampleTemplate
from src.core.db.repositories.sandbox import SandboxRepository
from src.core.examples import ExampleBooks, ExampleSpec
from src.core.external_api import ExternalApiBudget, ExternalApiHttp, ExternalApiStore
from src.core.workspace import WorkspaceContext, WorkspaceScope
from src.main import container


class DemoAdmin:
    # Без похожих символов: 0/O, 1/l/I, а также зеркальные пары.
    _ALPHABET = "abcdefghijkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789!@#$%^&*-_=+"

    @staticmethod
    def generate_password(length: int) -> str:
        if not 10 <= length <= 256:
            raise ValueError("Длина пароля: от 10 до 256 символов")
        while True:
            groups = [
                secrets.choice(string.ascii_lowercase),
                secrets.choice(string.ascii_uppercase),
                secrets.choice(string.digits),
                secrets.choice("!@#$%^&*-_=+"),
            ]
            groups += [secrets.choice(DemoAdmin._ALPHABET) for _ in range(length - len(groups))]
            secrets.SystemRandom().shuffle(groups)
            password = "".join(groups)
            # Интерактивный ввод и пересказ по телефону: не начинать и не
            # заканчивать спецсимволом.
            if password[0].isalnum() and password[-1].isalnum():
                return password

    @staticmethod
    async def create_account(username: str) -> None:
        username = username.strip().lower()
        if not username or len(username) > 80:
            raise ValueError("Логин должен содержать от 1 до 80 символов")
        password = DemoAdmin.generate_password(10)
        encoded = await asyncio.to_thread(PasswordHasher.hash, password)
        async with Session.begin() as session:
            existing = await session.scalar(select(Account).where(Account.username == username))
            if existing is not None:
                raise ValueError("Такой аккаунт уже существует")
            session.add(Account(username=username, password_hash=encoded))
        print(f"Аккаунт создан: {username}")
        print(f"Пароль: {password}")
        print("Публичная регистрация отключена.")

    @staticmethod
    async def reset_password(username: str) -> None:
        username = username.strip().lower()
        password = DemoAdmin.generate_password(10)
        encoded = await asyncio.to_thread(PasswordHasher.hash, password)
        async with Session.begin() as session:
            account = await session.scalar(select(Account).where(Account.username == username))
            if account is None:
                raise ValueError("Аккаунт не найден")
            account.password_hash = encoded
            account.is_active = True
        print(f"Пароль обновлён: {username}")
        print(f"Пароль: {password}")

    @staticmethod
    async def disable_account(username: str) -> None:
        username = username.strip().lower()
        async with Session.begin() as session:
            account = await session.scalar(select(Account).where(Account.username == username))
            if account is None:
                raise ValueError("Аккаунт не найден")
            account.is_active = False
        print(f"Аккаунт отключён: {username}")

    @staticmethod
    async def prepare_examples(max_api_calls: int = 60) -> None:
        # Это явная административная операция, а не действие при открытии страницы.
        with ExternalApiBudget(max_api_calls) as budget:
            try:
                for spec in ExampleBooks.scenarios():
                    async with Session() as session:
                        exists = await session.get(ExampleTemplate, spec.slug)
                    if exists and exists.snapshot.get("_example") == [{"revision": spec.revision}]:
                        print(f"{spec.slug}: уже подготовлен, пропускаем", flush=True)
                        continue
                    await DemoAdmin._prepare(spec)
                    print(f"{spec.slug}: подготовлен", flush=True)
            finally:
                print(
                    f"Новые HTTP-вызовы: {sum(budget.calls.values())}/{max_api_calls}; "
                    f"по провайдерам: {budget.calls}; ошибки HTTP: {budget.failures}",
                    flush=True,
                )

    @staticmethod
    async def _prepare(spec: ExampleSpec) -> None:
        simulation_at = datetime(2026, 9, 25, 8)
        workspace_id = uuid.uuid7()
        context = WorkspaceContext(
            user_id=uuid.uuid7(),
            workspace_id=workspace_id,
            username="example-preparation",
            simulation_at=simulation_at,
            retain_api_cache=True,
        )
        token = WorkspaceScope.set(context)
        try:
            books = ExampleBooks.build(spec, simulation_at)
            files = [
                PlanningUploadFile(
                    filename=name,
                    content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    data=data,
                )
                for name, data in books.items()
            ]
            async with container(scope=Scope.REQUEST) as request_container:
                planning = await request_container.get(PlanningService)
                result = await planning.import_initial_data(
                    files, DistributionMode.BALANCED, PlanStrategy.LNS
                )
                if result.status != "success":
                    raise ValueError(
                        f"Пример {spec.slug} не подготовлен: "
                        + ", ".join(item.error_code or "error" for item in result.regions)
                    )
                plans = await request_container.get(PlanService)
                for region in result.regions:
                    if region.plan_summary:
                        await plans.approve(region.plan_summary.id)
            async with Session() as session:
                WorkspaceIsolation.install(session.sync_session, workspace_id)
                await DemoAdmin._warm_geometry(session)
                snapshot = await SandboxRepository(session).capture()
                snapshot["_example"] = [{"revision": spec.revision}]
            async with Session.begin() as session:
                statement = insert(ExampleTemplate).values(
                    slug=spec.slug,
                    title=spec.title,
                    description=spec.description,
                    simulation_at=simulation_at,
                    snapshot=snapshot,
                )
                # Заменяется только этот готовый шаблон, уже открытые песочницы не меняются.
                await session.execute(
                    statement.on_conflict_do_update(
                        index_elements=[ExampleTemplate.slug],
                        set_={
                            "title": statement.excluded.title,
                            "description": statement.excluded.description,
                            "simulation_at": statement.excluded.simulation_at,
                            "snapshot": statement.excluded.snapshot,
                        },
                    )
                )
        finally:
            WorkspaceScope.reset(token)

    @staticmethod
    async def _warm_geometry(session: AsyncSession) -> None:
        engineers = (await session.scalars(select(Engineer))).all()
        requests = {item.id: item for item in (await session.scalars(select(Request))).all()}
        route_points: list[tuple[VehicleType, list[tuple[float, float]]]] = []
        for engineer in engineers:
            stops = (
                await session.scalars(
                    select(PlanStop)
                    .where(PlanStop.engineer_id == engineer.id)
                    .order_by(PlanStop.sequence_number)
                )
            ).all()
            points = [
                DemoAdmin._coordinates(
                    engineer.start_point_longitude, engineer.start_point_latitude
                )
            ]
            points.extend(
                DemoAdmin._coordinates(
                    requests[stop.request_id].longitude, requests[stop.request_id].latitude
                )
                for stop in stops
            )
            points = [
                point
                for index, point in enumerate(points)
                if index == 0 or point != points[index - 1]
            ]
            route_points.append((engineer.vehicle_type, points))
        await session.rollback()
        async with httpx.AsyncClient(
            base_url=cfg.dgis.base_url, timeout=cfg.dgis.timeout_seconds
        ) as client:
            transport = ExternalApiHttp(client, ExternalApiStore(Session))
            for vehicle, points in route_points:
                for path, payload in DemoAdmin.geometry_requests(vehicle, points):
                    body = await DemoAdmin._fetch_geometry(transport, path, payload)
                    # Как на карте: если ОТ не найден, инженер идёт пешком.
                    if path == "/public_transport/2.0" and (
                        not isinstance(body, list) or not body or not body[0].get("movements")
                    ):
                        source, target = payload["source"], payload["target"]
                        walk = {
                            "points": [
                                {"type": "stop", **source["point"]},
                                {"type": "stop", **target["point"]},
                            ],
                            "transport": "walking",
                            "output": "detailed",
                            "locale": "ru",
                        }
                        await DemoAdmin._fetch_geometry(transport, "/routing/7.0.0/global", walk)

    @staticmethod
    async def _fetch_geometry(transport: ExternalApiHttp, path: str, payload: dict) -> dict | list:
        try:
            response = await transport.post(
                path,
                payload=payload,
                provider="dgis-routing",
                keys=cfg.dgis.routing_api_keys or [*cfg.dgis.api_keys, cfg.dgis.api_key],
                credential="query",
            )
        except httpx.HTTPError:
            # URL HTTP-клиента содержит секретный ключ в query.
            raise ValueError("Сервис геометрии недоступен") from None
        if response.status_code != 200:
            raise ValueError("Не удалось подготовить геометрию маршрута примера")
        body = response.json()
        if path == "/routing/7.0.0/global" and (
            not isinstance(body, dict) or body.get("status") != "OK" or not body.get("result")
        ):
            raise ValueError("Не удалось подготовить геометрию маршрута примера")
        if path == "/public_transport/2.0" and not isinstance(body, list):
            raise ValueError("Не удалось подготовить маршрут общественного транспорта")
        return body

    @staticmethod
    def geometry_requests(
        vehicle: VehicleType, points: list[tuple[float, float]]
    ) -> list[tuple[str, dict]]:
        """Повторяет payload карты: попадание в серверный кэш зависит от всех полей."""
        if vehicle == VehicleType.PUBLIC_TRANSPORT:
            return [
                (
                    "/public_transport/2.0",
                    {
                        "locale": "ru",
                        "source": {"point": {"lon": start[0], "lat": start[1]}},
                        "target": {"point": {"lon": end[0], "lat": end[1]}},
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
                for start, end in zip(points, points[1:], strict=False)
            ]
        transport = {
            VehicleType.CAR: "driving",
            VehicleType.PEDESTRIAN: "walking",
            VehicleType.BICYCLE: "bicycle",
        }[vehicle]
        result = []
        for start in range(0, len(points) - 1, 9):
            chunk = points[start : start + 10]
            result.append(
                (
                    "/routing/7.0.0/global",
                    {
                        "points": [
                            {
                                "type": "stop" if index in (0, len(chunk) - 1) else "pref",
                                "lon": lon,
                                "lat": lat,
                            }
                            for index, (lon, lat) in enumerate(chunk)
                        ],
                        "transport": transport,
                        "output": "detailed",
                        "locale": "ru",
                    },
                )
            )
        return result

    @staticmethod
    def _coordinates(lon: Decimal | None, lat: Decimal | None) -> tuple[float, float]:
        if lon is None or lat is None:
            raise ValueError("У примера отсутствуют координаты")
        return float(lon), float(lat)


async def run() -> None:
    parser = argparse.ArgumentParser(description="Закрытый демонстрационный стенд")
    commands = parser.add_subparsers(dest="command", required=True)
    account = commands.add_parser("create-user", help="Создать аккаунт с автогенерацией пароля")
    account.add_argument("username")
    reset = commands.add_parser("reset-password", help="Выдать новый автогенерированный пароль")
    reset.add_argument("username")
    disable = commands.add_parser("disable-user", help="Отключить доступ")
    disable.add_argument("username")
    prepare = commands.add_parser(
        "prepare-examples", help="Однократные реальные вызовы геокодера и маршрутизации"
    )
    prepare.add_argument("--allow-external-api", action="store_true", required=True)
    prepare.add_argument(
        "--max-api-calls",
        type=int,
        default=60,
        help="Общий лимит новых HTTP-вызовов; 0 — только сохранённые ответы",
    )
    books = commands.add_parser("example-files", help="Создать три пары синтетических XLSX")
    books.add_argument("directory", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "create-user":
            await DemoAdmin.create_account(args.username)
        elif args.command == "reset-password":
            await DemoAdmin.reset_password(args.username)
        elif args.command == "disable-user":
            await DemoAdmin.disable_account(args.username)
        elif args.command == "prepare-examples":
            await DemoAdmin.prepare_examples(args.max_api_calls)
        else:
            args.directory.mkdir(parents=True, exist_ok=True)
            for spec in ExampleBooks.scenarios():
                for name, data in ExampleBooks.build(spec, datetime(2026, 9, 25, 8)).items():
                    destination = args.directory / name
                    with destination.open("xb") as file:
                        file.write(data)
            print("Созданы три пары XLSX; дата сценариев — 2026-09-25.")
    finally:
        await container.close()
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(run())

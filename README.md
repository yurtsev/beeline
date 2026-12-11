# Планирование выездов инженеров «Билайн Бизнес»

Рабочее место диспетчера: загрузка заявок и инженеров, построение маршрутов на день,
утверждение плана, перепланирование при изменениях, просмотр карты и выгрузка отчётов.
Система планирует каждый из трёх округов независимо: Восток, Юго-восток и Югоцентр.

В репозитории один backend на FastAPI и frontend на React/Vite. Алгоритм работает
внутри backend; DaData геокодирует адреса, OSRM или 2ГИС поставляет матрицы времени
пути, PostgreSQL хранит версии планов, S3/MinIO — исходные файлы и временные экспорты.
Это не набор развёртываемых микросервисов.

## Быстрый запуск (всё в Docker)

Нужен только Docker с Compose v2.24+, а также ключи DaData и 2ГИС.

```bash
cp -n backend/.env.example backend/.env   # параметры контейнеров
cp -n frontend/.env.example frontend/.env # upstream nginx
cp -n backend/config.toml.example backend/config.toml # все настройки приложения и ключи
docker compose up -d --build
```

Это те же два файла, что и для разработки: отдельного корневого `.env` нет.

Откройте <http://localhost:8088>. Это единственный адрес, нужный пользователю:
nginx отдаёт приложение и проксирует `/api` и `/dgis-routing` на backend.
Backend выбирает ключ маршрутов из пула и кэширует ответ. В браузере не видно ни адреса backend,
ни ключа маршрутизации; виден только ключ карты MapGL — он публичный по своей
природе, ограничьте его по домену в кабинете 2ГИС. Postgres, MinIO, backend и
мониторинг слушают только `127.0.0.1`. Чтобы открыть приложение в локальной сети,
запустите `FRONTEND_HOST=0.0.0.0 docker compose up -d` (порт — `FRONTEND_PORT`).
Остановить: `docker compose down`.
После правок во фронте достаточно `docker compose up -d --build --no-deps frontend` —
без `--no-deps` Compose пересоздаст и backend.

Сервисы бэкенда описаны в `backend/docker-compose.yml` и подключаются корневым
`docker-compose.yml` со своим `backend/.env`: в нём только параметры контейнеров.
`backend/config.toml` монтируется read-only в backend, migrate и настройщик lifecycle.
API-ключи задаются только в TOML: `geocoding.api_keys`, `dgis.api_keys`,
`dgis.routing_api_keys`; публичные ключи карты — `map.api_keys`.
Браузер получает только публичный пул через `GET /api/map/config`, не из сборки.
Одиночный `map.api_key` поддерживается как последний резервный ключ.

## Разработка

```bash
cd backend && cp -n .env.example .env && cp -n config.toml.example config.toml && make up
cd ../frontend && npm ci && cp -n .env.example .env && npm run dev
```

Frontend: <http://localhost:5173>, backend: <http://localhost:8000>, интерактивная
схема API: <http://localhost:8000/docs>. Vite перенаправляет `/api` на backend и
`/dgis-routing` на backend. Ключи и остальные настройки приложения — в TOML.
Для строгой проверки интеграции запускайте frontend с `VITE_DEMO_MODE=false npm run dev`.
Если backend отвечает, но планов нет, интерфейс остаётся в API-режиме и показывает
пустой округ. По умолчанию Compose занимает порт PostgreSQL `127.0.0.1:5432`;
если он занят, настройте локальный override, не меняя общие файлы проекта.
Остановить стек: `cd backend && make down`.

Первичный импорт принимает **две XLSX-книги на округ** — заявки и инженеры — с датой
текущего рабочего дня по Москве; по умолчанию считает `balanced` + `lns`. CSV не
поддерживается. Исторические книги без режима симуляции не подходят.
Контрольное распределение из исходных материалов не заменяет книгу инженеров.

## Команды разработчика

Из корня репозитория:

```bash
make install             # зависимости backend (uv sync) и frontend (npm ci)
make up                  # весь стек в Docker, http://localhost:8088
make down
make check               # backend: ruff + mypy; frontend: prettier + eslint + tsc
make test                # backend unit + frontend vitest
make test-integration    # backend: PostgreSQL в Docker
make test-e2e            # backend: пользовательские цепочки в Docker
make test-full           # backend: unit + integration + e2e
make migrate MSG="..."   # новая alembic-миграция
make upgrade             # применить миграции
```

Изменения схемы БД дополнительно проверяются `make test-integration`. Полный
список целей — `make help`. Те же проверки запускает CI
(`.github/workflows/ci.yml`).

## Методичка агента и CI

- [AGENTS.md](AGENTS.md) — точка входа: карта репозитория, команды, жёсткие правила.
- `.claude/` — нормативная методичка (архитектура, кодстайл, тесты, git flow,
  рефакторинг, система) и повторяемые процедуры в `.claude/skills/`.
- [PROJECT_CONTEXT.md](PROJECT_CONTEXT.md) — продуктовая выжимка: сценарии,
  правила предметной области и техническая карта.

## Ориентиры для разработчика

Для технической комиссии подготовлен отдельный подробный комплект: [технический путеводитель](tech-commission/README.md). В нём есть запуск, сквозное демо, API, алгоритм и архитектура обеих частей.

- [Архитектура и карта репозитория](docs/ARCHITECTURE.md) — компоненты и путь запроса.
- [Backend: реальные сценарии и HTTP-контракт](docs/BACKEND.md) — Excel, планы,
  события, ответы и ошибки.
- [Frontend: экраны и интеграция](docs/FRONTEND.md) — карта, режимы данных,
  пользовательские действия и ограничения.
- [Материалы заказчика и приоритет источников](docs/README.md) — ТЗ и уточнения.
- [Backend README](backend/README.md) и [frontend README](frontend/README.md) — команды
  для разработки каждого приложения.

`backend/src/api/` содержит маршруты и сценарии, `backend/src/core/` — БД,
алгоритм и внешние интеграции; `frontend/src/pages/` — три экрана,
`frontend/src/hooks/usePlanner.ts` — загрузку и адаптацию планов,
`frontend/src/api/` — HTTP и типы. Действующий контракт — в `/docs` backend;
целевые user cases — в [`backend/docs/user-case/`](backend/docs/user-case/README.md).
При расхождении старой спецификации с поведением проверяйте код и OpenAPI.

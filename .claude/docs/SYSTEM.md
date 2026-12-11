# SYSTEM.md

Как приложения живут вместе: один Docker Compose стек, PostgreSQL, S3/MinIO,
внешние системы и наблюдаемость. Устройство кода — [ARCHITECTURE.md](./ARCHITECTURE.md).

## Топология

```
Браузер
  │  http://localhost:8088
  ▼
nginx (frontend)
  ├── /              → статика React
  ├── /api           → backend:8000
  └── /dgis-routing  → routing.api.2gis.com (+ ключ на сервере)
        │
        ▼
backend (FastAPI, один процесс)
  ├── PostgreSQL
  ├── MinIO / S3
  ├── DaData
  ├── OSRM или 2ГИС Distance Matrix
  └── 2ГИС Routing
```

- Backend — не набор микросервисов. Алгоритм планирования работает внутри
  процесса.
- Frontend не знает адрес backend: nginx проксирует `/api`.
- Ключ маршрутизации 2ГИС не попадает в браузер: его выбирает backend;
  nginx и Vite только проксируют авторизованные запросы.
- Ключ карты MapGL публичный по своей природе; остальные ключи — секреты.

## Компоненты Compose

| Сервис | Назначение |
|---|---|
| `frontend` | nginx + собранный React |
| `backend` | FastAPI |
| `migrate` | одноразовый прогон Alembic |
| `postgres` | PostgreSQL |
| `minio` | S3-совместимое хранилище |
| `minio-init` | создание бакетов |
| `minio-export-lifecycle` | удаление старых экспортов |
| `prometheus` | сбор метрик |
| `loki` | сбор логов |
| `promtail` | доставка логов Docker → Loki |
| `grafana` | дашборды |

Корневой `docker-compose.yml` подключает `backend/docker-compose.yml` и
добавляет frontend. Отдельного корневого `.env` нет.

## Конфиг и секреты

- Приложение: все API-ключи и настройки в `backend/config.toml` (не в git);
  структура — `config.toml.example` и `src/config/config.py`. Compose монтирует
  рабочий TOML read-only; он не включается в образ.
- `backend/.env` — только параметры контейнеров PostgreSQL/MinIO/мониторинга;
  `frontend/.env` — upstream nginx. Шаблоны — `*.example`.
- Публичный пул `map.api_keys` frontend получает через `/api/map/config`;
  одиночный `map.api_key` остаётся резервом для совместимости.
  Серверные пулы DaData/2ГИС остаются только на backend.
- Секреты не читаются, не выводятся и не коммитятся. В документации —
  только явно фиктивные значения.
- Обязательные настройки проверяются на старте; сервис не поднимается с
  пустым критичным полем.

## Наблюдаемость

- **Логи** — структурный JSON в stdout. В каждой записи `level`, `src`,
  `message`, `trace_id` и поля `extra`.
- **trace_id** — идентификатор текущего спана OpenTelemetry. Он же
  `X-Request-ID` ответа и `request_id` ошибки.
- **Request-логи** — метод, путь, статус, длительность; health и `/metrics`
  не логируются как запросы.
- **Метрики** — `http_requests_total`, `http_request_duration_seconds`,
  `http_requests_active` на `/metrics`. Метка `path` — шаблон маршрута, а не
  фактический путь.
- **Трейсинг** — FastAPI, SQLAlchemy, httpx; экспорт OTLP, включается
  конфигом. Без настроенного коллектора приложение работает.
- **Health** — `/health/live` (процесс жив) и `/health/ready` (БД
  доступна).
- Ошибки логируются один раз, с `code`, `layer`, `status`, `untranslated` и
  цепочкой `chain`.

## Внешние системы

- **DaData** — геокодинг адресов заявок и офиса. Ошибка адреса — доменная
  ошибка, а не 500.
- **OSRM** — матрицы времени без пробок; публичный сервер имеет лимит
  точек.
- **2ГИС Distance Matrix** — матрицы с пробками; лимиты и retry в конфиге.
- **2ГИС Routing** — геометрия маршрутов для карты; запрос идёт через
  серверный прокси.
- S3/MinIO — исходные файлы, ответы геокодера, планы, экспорты. Экспорты
  приватные и удаляются по сроку.

Все клиенты: timeout из конфига, перевод ошибок в ошибки пакета, retry
только для идемпотентных операций, без PII в логах.

## Запуск

```bash
make install
cp -n backend/.env.example backend/.env
cp -n frontend/.env.example frontend/.env
make up            # http://localhost:8088
make down
make logs
```

Для разработки без Docker:

```bash
cd backend && make run     # :8000
cd frontend && npm run dev # :5173
```

Vite проксирует `/api` и `/dgis-routing` так же, как nginx.

## Выкатка

- Изменение схемы — миграция до старта новой версии кода.
- Backend собирается образом `project_backend:latest`; Compose поднимает
  его после `migrate`.
- Frontend собирается с `VITE_DEMO_MODE=false`; ключи маршрутизации
  передаются nginx в рантайме.
- Health/readiness используются для проверки готовности после старта.
- Откат — предыдущий образ и, при необходимости, downgrade миграции по
  правилам `RULES.md`.

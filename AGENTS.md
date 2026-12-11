# AGENTS.md

Рабочая инструкция для агентов в репозитории «Планирование выездов инженеров
Билайн Бизнес». Файл загружается харнессом автоматически. Для нетривиальной
задачи сначала открой [.claude/rules/core.md](.claude/rules/core.md): он
объясняет, какой документ из `.claude/docs/` нужен под задачу.

## Что это за проект

Рабочее место диспетчера: загрузка заявок и инженеров, построение маршрутов
на день, утверждение плана, перепланирование при изменениях, карта и выгрузка
отчётов. Три округа планируются независимо: Восток, Юго-восток, Югоцентр.

В одном репозитории два приложения:

- `backend/` — FastAPI, алгоритм планирования, PostgreSQL, S3/MinIO,
  интеграции DaData, OSRM и 2ГИС;
- `frontend/` — React + Vite, карта MapGL, экраны диспетчера.

Это не набор развёртываемых микросервисов. Backend — один процесс, алгоритм
живёт внутри него. Внешние системы вызываются по HTTP.

## Карта репозитория

| Путь | Что это |
|---|---|
| `backend/src/api/<domain>/` | HTTP-слой и бизнес-логика домена: router, schemas, service, presenter, parser, dto |
| `backend/src/core/` | БД, алгоритм, клиенты внешних систем, DI, логи, метрики, ошибки |
| `backend/tests/` | unit, integration, e2e; каталог сценариев `scenarios.toml` |
| `backend/alembic/` | миграции PostgreSQL |
| `backend/deploy/` | Prometheus, Grafana, Promtail |
| `frontend/src/api/` | HTTP-клиент и типы backend-контракта |
| `frontend/src/pages/` | три экрана: планирование, журнал, дашборд |
| `frontend/src/hooks/usePlanner.ts` | загрузка и адаптация планов |
| `docs/` | архитектура, backend, frontend, git flow, материалы заказчика |
| `.claude/` | методичка агента: правила, архитектура, кодстайл, тесты, git |
| `docker-compose.yml` | весь стек: frontend, backend, PostgreSQL, MinIO, мониторинг |

Корневой `docker-compose.yml` подключает `backend/docker-compose.yml`; отдельного
корневого `.env` нет. Секреты и адреса — в `backend/.env` и `frontend/.env`
(шаблоны — `*.example`).

## Команды

```bash
make install            # зависимости backend (uv) и frontend (npm ci)
make up                 # весь стек в Docker, http://localhost:8088
make down
make logs

make check              # backend: ruff + mypy; frontend: prettier + eslint + tsc
make test               # backend unit + frontend vitest
make test-backend       # backend unit без Docker и сети
make test-integration   # backend: PostgreSQL в Docker
make test-e2e           # backend: пользовательские цепочки в Docker
make test-full          # backend: unit + integration + e2e
make lint-fix           # автоформат и автоисправления

cd backend && make migrate MSG="..."   # новая alembic-миграция
cd backend && make upgrade             # применить миграции
```

Пакетный менеджер backend — `uv`, frontend — `npm` (есть `package-lock.json`).
Перед сдачей задачи обязательны `make check` и `make test`; изменения схемы
БД — ещё `make test-integration`.

## Правила, которые нельзя нарушать

- Деструктивные операции с данными (`DROP`, `TRUNCATE`, массовые `DELETE`/
  `UPDATE`, удаление томов) — только после подтверждения конкретной команды
  и цели.
- Изменение схемы — только новой миграцией; существующая миграция правится
  только если пользователь подтвердил, что она нигде не применена.
- Внешние side effects (S3, DaData, OSRM, 2ГИС, отправка данных наружу) — не
  ради проверки рефакторинга и не внутри транзакции PostgreSQL.
- Не менять зависимости, версии, порты, volumes и CI попутно с доменной
  задачей: это отдельный scope.
- Не коммитить и не пушить без прямой просьбы. Автор коммита — пользователь;
  упоминания модели, Claude и `Co-Authored-By` не добавляются.

## Приоритет документов

1. `.claude/docs/RULES.md` — жёсткие запреты.
2. `.claude/docs/ARCHITECTURE.md` и `CODE_STYLE.md` — размещение кода, слои,
   стиль. Существующий код не является прецедентом, если нарушает их.
3. `.claude/docs/TESTING.md` — как проверяется поведение.
4. `.claude/docs/GIT.md` — ветки, коммиты, push.
5. `.claude/docs/REFACTORING.md` — процесс изменения структуры.
6. `docs/source_files/TECHNICAL_CONSTRAINTS.md` и
   `docs/team_discussions/SUMMARY.md` — продуктовые требования.
7. `docs/ARCHITECTURE.md`, `docs/BACKEND.md`, `docs/FRONTEND.md` — описание
   текущей реализации.

При реальном противоречии требований нельзя молча выбирать удобный вариант:
остановись, назови конфликт и запроси решение пользователя.


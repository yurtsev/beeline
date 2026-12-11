---
name: add-migration
description: Create a new Alembic migration for the backend, checking multiple heads, compatibility with the running previous version and non-reversible downgrades before generating it. Use whenever a SQLAlchemy model in backend/src/core/db/models/ is added or changed and a migration is needed.
---

# add-migration

Создаёт alembic-миграцию backend'а через
`cd backend && make migrate MSG="..."`, но не запускает её вслепую —
проверяет head'ы и содержимое до применения.

Все команды и пути — от `backend/`. Autogenerate сравнивает модели с
реальной БД, поэтому нужен доступ к PostgreSQL (локально — `make up` или
поднятый Compose). Если БД недоступна, подготовь модели и скажи
пользователю, какой шаг остался.

Правила миграций — [RULES.md](../../docs/RULES.md), раздел «Миграции».

## Шаги

1. **Проверь модель.** Новая/изменённая SQLAlchemy-модель в
   `src/core/db/models/` импортирована в `src/core/db/models/__init__.py` —
   иначе Alembic её не увидит.

2. **Проверь текущий head(ы).** Пройдись по `backend/alembic/versions/`,
   собери пары `revision`/`down_revision`, найди revision id, на который
   никто не ссылается как на `down_revision`. Если head'ов несколько —
   сначала сведи их, не создавай новую ветку миграций.

3. **Сгенерируй.** `make migrate MSG="short_english_description"`.
   Имя — осмысленное, snake_case; не выдумывай новую префиксную схему без
   согласования.

4. **Прочитай миграцию целиком.** Проверь:
   - `upgrade` создаёт/меняет только ожидаемое;
   - `downgrade` действительно откатывает и не теряет данные молча;
   - enum, nullable, default, индексы и constraints;
   - нет случайных `DROP`/`DELETE` и чужих таблиц;
   - миграция совместима с предыдущей версией кода на время выкатки.

5. **Примени и проверь.** `make upgrade`, затем `make test-integration`.
   Если миграция необратима или требует backfill — назови это пользователю
   до применения.

6. **Обнови каталог тестов**, если появился integration-сценарий миграции:
   `make test-matrix-update`.

---
name: check-contract
description: Check the backend OpenAPI contract against frontend types and API calls after changing an endpoint, request/response schema or error format. Use for any cross-cutting API change between backend and frontend.
---

# check-contract

Проверяет, что backend и frontend договорились об одном контракте.

## Когда

- изменился маршрут, вход/выход или ошибка backend;
- изменился `frontend/src/api/types.ts`, `client.ts` или `services.ts`;
- появился новый экран, который вызывает API.

## Шаги

1. **Найди владельца контракта.** Backend-схемы — в
   `backend/src/api/<domain>/schemas.py`; OpenAPI — `http://localhost:8000/docs`
   или `/openapi.json` при запущенном backend. Frontend-типы —
   `frontend/src/api/types.ts`.

2. **Сверь поля.** Имена, типы, обязательность, enum-значения, форматы дат
   и чисел. Отдельно проверь ошибки: `detail`, `details`, `code`, статусы.

3. **Сверь вызовы.** `frontend/src/api/services.ts` и `client.ts` должны
   использовать те же пути, методы, query и тело. Проверь адаптацию в
   `hooks/usePlanner.ts`: поля не теряются и не переименовываются молча.

4. **Сформулируй изменение.** Что меняется, кто потребитель, что должно
   сохраниться. Если контракт ломается — назови это пользователю до правок
   и предложи совместимый вариант.

5. **Проверь.** Backend: `make check`, unit-тесты HTTP-контракта. Frontend:
   `npm run check`, `npm run build`. Сквозной сценарий — через демо-режим
   `VITE_DEMO_MODE=false` и реальный backend.

6. **Обнови документацию контракта**, если она есть в `docs/` или
   `backend/docs/`. Не оставляй OpenAPI и frontend-типы в разных мирах.

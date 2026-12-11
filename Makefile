SHELL := /bin/bash

.PHONY: help install up down build logs ps \
        check check-backend check-frontend \
        format lint lint-fix typecheck \
        test test-backend test-frontend test-integration test-e2e test-full test-matrix test-matrix-update \
        migrate upgrade downgrade run

help:
	@echo ""
	@echo "  Планирование выездов инженеров — монорепо backend + frontend"
	@echo ""
	@echo "  Запуск"
	@echo "    install                   зависимости backend (uv) и frontend (npm ci)"
	@echo "    up                        весь стек в Docker, http://localhost:8088"
	@echo "    down                      остановить стек"
	@echo "    build                     пересобрать образы"
	@echo "    logs                      логи контейнеров"
	@echo "    ps                        статус контейнеров"
	@echo "    run                       backend и frontend локально без Docker"
	@echo ""
	@echo "  Качество кода"
	@echo "    check                     backend (ruff + mypy) и frontend (prettier + eslint + tsc)"
	@echo "    format                    форматирование ruff и prettier"
	@echo "    lint                      проверка линтерами"
	@echo "    lint-fix                  автоисправления"
	@echo "    typecheck                 mypy и tsc"
	@echo ""
	@echo "  Тесты"
	@echo "    test                      backend unit + frontend vitest"
	@echo "    test-backend              backend unit без Docker и сети"
	@echo "    test-frontend             frontend vitest"
	@echo "    test-integration          backend: PostgreSQL в Docker"
	@echo "    test-e2e                  backend: пользовательские цепочки в Docker"
	@echo "    test-full                 backend: unit + integration + e2e"
	@echo "    test-matrix               проверить каталог сценариев"
	@echo "    test-matrix-update        перегенерировать TEST_MATRIX.md"
	@echo ""
	@echo "  База данных"
	@echo "    migrate MSG=\"...\"         новая alembic-миграция"
	@echo "    upgrade                   применить миграции"
	@echo "    downgrade REV=<rev>       откатить до ревизии"
	@echo ""

install:
	cd backend && uv sync
	cd frontend && npm ci

up:
	docker compose up -d --build

down:
	docker compose down

build:
	docker compose build

logs:
	docker compose logs -f

ps:
	docker compose ps

check: check-backend check-frontend

check-backend:
	cd backend && $(MAKE) check

check-frontend:
	cd frontend && npm run check

format:
	cd backend && $(MAKE) format
	cd frontend && npm run format

lint:
	cd backend && $(MAKE) lint
	cd frontend && npm run lint

lint-fix:
	cd backend && $(MAKE) lint-fix
	cd frontend && npm run lint:fix
	cd frontend && npm run format

typecheck:
	cd backend && $(MAKE) typecheck
	cd frontend && npm run typecheck

test: test-backend test-frontend

test-backend:
	cd backend && $(MAKE) test

test-frontend:
	cd frontend && npm run test

test-integration:
	cd backend && $(MAKE) test-integration

test-e2e:
	cd backend && $(MAKE) test-e2e

test-full:
	cd backend && $(MAKE) test-full

test-matrix:
	cd backend && $(MAKE) test-matrix

test-matrix-update:
	cd backend && $(MAKE) test-matrix-update

migrate:
	cd backend && $(MAKE) migrate MSG="$(MSG)"

upgrade:
	cd backend && $(MAKE) upgrade

downgrade:
	cd backend && $(MAKE) downgrade REV="$(REV)"

run:
	@echo "Запусти в двух терминалах:"
	@echo "  cd backend && make run"
	@echo "  cd frontend && npm run dev"

.PHONY: dev up down build logs restart ps shell \
        migrate migrate-create migrate-downgrade \
        frontend-logs \
        prod-up prod-down prod-build prod-logs

# ─── Local (no Docker) ────────────────────────────────────────────────────────

dev:
	cd backend && fastapi dev main.py

# ─── Dev (docker-compose.yml + docker-compose.override.yml) ──────────────────

up:
	docker compose up -d

down:
	docker compose down

build:
	docker compose build

logs:
	docker compose logs -f backend

worker-logs:
	docker compose logs -f worker

frontend-logs:
	docker compose logs -f frontend

restart:
	docker compose up -d backend

worker-restart:
	docker compose up -d worker

ps:
	docker compose ps

shell:
	docker compose exec backend bash

# ─── Migrations (chạy bên trong Docker) ─────────────────────────────────────
# Usage:
#   make migrate                    → apply tất cả migrations pending
#   make migrate-create msg="..."   → tạo migration mới từ model changes
#   make migrate-downgrade          → rollback 1 bước

migrate:
	docker compose exec backend alembic upgrade head

migrate-create:
	docker compose exec backend alembic revision --autogenerate -m "$(msg)"

migrate-downgrade:
	docker compose exec backend alembic downgrade -1

# ─── Production (docker-compose.yml + docker-compose.prod.yml) ───────────────

prod-up:
	docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d

prod-down:
	docker compose -f docker-compose.yml -f docker-compose.prod.yml down

prod-build:
	docker compose -f docker-compose.yml -f docker-compose.prod.yml build

prod-logs:
	docker compose -f docker-compose.yml -f docker-compose.prod.yml logs -f backend

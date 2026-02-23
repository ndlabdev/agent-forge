.PHONY: dev up down build logs restart ps shell \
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

restart:
	docker compose restart backend

ps:
	docker compose ps

shell:
	docker compose exec backend bash

# ─── Production (docker-compose.yml + docker-compose.prod.yml) ───────────────

prod-up:
	docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d

prod-down:
	docker compose -f docker-compose.yml -f docker-compose.prod.yml down

prod-build:
	docker compose -f docker-compose.yml -f docker-compose.prod.yml build

prod-logs:
	docker compose -f docker-compose.yml -f docker-compose.prod.yml logs -f backend

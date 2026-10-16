.PHONY: setup dev test build phoenix-up phoenix-down phoenix-logs phoenix-status

setup:
	cd backend && uv sync
	cd backend && uv run python manage.py migrate
	cd backend && uv run python manage.py seed_demo --if-empty
	cd frontend && npm ci

dev:
	bash scripts/dev.sh

test:
	cd backend && uv run python manage.py test freight orchestration

build:
	cd frontend && npm run build

phoenix-up:
	docker compose -f compose.phoenix.yml up -d --wait --wait-timeout 180

phoenix-down:
	docker compose -f compose.phoenix.yml down

phoenix-logs:
	docker compose -f compose.phoenix.yml logs --tail 100 -f phoenix

phoenix-status:
	docker compose -f compose.phoenix.yml ps

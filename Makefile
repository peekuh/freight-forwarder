.PHONY: setup dev test build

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

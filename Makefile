.PHONY: help dev prod test test-backend test-frontend test-postgres security build down clean

help:
	@echo "make dev            - start the dev server (http://localhost:5000, live reload, Ctrl+C to stop)"
	@echo "make prod           - start the full prod stack in the background (http://localhost:8000: nginx -> gunicorn -> postgres)"
	@echo "make test           - run both SQLite-backed test suites inside the dev image"
	@echo "make test-backend   - run the pytest suite inside the dev image (SQLite)"
	@echo "make test-frontend  - run the Jest suite inside the dev image"
	@echo "make test-postgres  - run the Postgres-backed pytest suite against a throwaway Postgres"
	@echo "make security       - run npm audit against the frontend's npm dependencies inside the dev image"
	@echo "make build          - build the dev, prod, and nginx images without starting anything"
	@echo "make down           - stop whichever services are running"
	@echo "make clean          - stop everything and remove volumes (wipes Postgres data + dev's node_modules)"

# docker-compose.yml requires POSTGRES_PASSWORD (no insecure default baked
# in) -- every target below invokes `docker compose`, which interpolates
# the *entire* file up front regardless of which service you're targeting,
# so a missing .env fails every target, not just the Postgres ones. If
# .env doesn't exist yet, generate one with a random password rather than
# making first-time setup a hard failure.
.env:
	@echo "No .env found -- generating one with a random POSTGRES_PASSWORD (see .env.example)."
	@printf 'POSTGRES_USER=radiocalico\nPOSTGRES_PASSWORD=%s\nPOSTGRES_DB=radiocalico\n' "$$(python3 -c 'import secrets; print(secrets.token_hex(16))')" > .env

dev: .env
	docker compose up --build dev

prod: .env
	docker compose up -d --build nginx

test: test-backend test-frontend

test-backend: .env
	docker compose run --rm dev python -m pytest

test-frontend: .env
	docker compose run --rm dev npx jest

test-postgres: .env
	docker compose --profile test run --rm test-postgres; \
	status=$$?; \
	docker compose --profile test stop postgres-test >/dev/null; \
	exit $$status

# npm audit reads app/package-lock.json, so this needs node_modules installed
# (the dev image's `npm ci`) rather than the prod/nginx images, which have no
# Node in them at all.
security: .env
	docker compose run --rm dev npm audit

build: .env
	docker compose build dev prod nginx

down: .env
	docker compose down

clean: .env
	docker compose down -v

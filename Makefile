.PHONY: help dev prod test test-backend test-frontend build down clean

help:
	@echo "make dev            - start the dev server (http://localhost:5000, live reload, Ctrl+C to stop)"
	@echo "make prod           - start the full prod stack in the background (http://localhost:8000: nginx -> gunicorn -> postgres)"
	@echo "make test           - run both test suites inside the dev image"
	@echo "make test-backend   - run the pytest suite inside the dev image"
	@echo "make test-frontend  - run the Jest suite inside the dev image"
	@echo "make build          - build the dev, prod, and nginx images without starting anything"
	@echo "make down           - stop whichever services are running"
	@echo "make clean          - stop everything and remove volumes (wipes Postgres data + dev's node_modules)"

dev:
	docker compose up --build dev

prod:
	docker compose up -d --build nginx

test: test-backend test-frontend

test-backend:
	docker compose run --rm dev python -m pytest

test-frontend:
	docker compose run --rm dev npx jest

build:
	docker compose build dev prod nginx

down:
	docker compose down

clean:
	docker compose down -v

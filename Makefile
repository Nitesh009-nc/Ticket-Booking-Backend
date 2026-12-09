
.PHONY: up down logs test lint format migrate seed load-test

up:
	docker compose up --build -d

down:
	docker compose down

logs:
	docker compose logs -f api

test:
	pytest

lint:
	ruff check .

format:
	ruff format .

migrate:
	alembic upgrade head

seed:
	python -m scripts.seed

load-test:
	locust -f locust/locustfile.py

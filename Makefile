.PHONY: up down logs test test-docker lint format migrate seed load-test

up:
	docker compose up --build -d

down:
	docker compose down

logs:
	docker compose logs -f api

test:
	pytest

test-docker:
	docker compose up -d db redis
	docker compose run --rm --no-deps api \
		sh -c "pip install -q -r requirements-dev.txt && pytest -q"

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

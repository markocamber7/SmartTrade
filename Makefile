.PHONY: up down logs test lint fmt backend-dev web-dev vapid lab lab-random migrate demo

up: .env
	docker compose up -d --build
	@echo "Web: http://localhost:8080   API: http://localhost:8000/api/health"

.env:
	cp .env.example .env

down:
	docker compose down

logs:
	docker compose logs -f --tail=100

migrate:
	docker compose exec api alembic upgrade head

test:
	cd backend && .venv/bin/pytest -q
	cd frontend && npm run lint && npm run typecheck && npm test

lint:
	cd backend && .venv/bin/ruff check . && .venv/bin/ruff format --check . && .venv/bin/mypy app engine lab
	cd frontend && npm run lint && npm run typecheck

fmt:
	cd backend && .venv/bin/ruff format . && .venv/bin/ruff check --fix .

backend-dev:
	cd backend && .venv/bin/uvicorn app.main:app --reload

web-dev:
	cd frontend && npm run dev

vapid:
	cd backend && .venv/bin/python ../scripts/gen_vapid.py

lab:
	cd backend && .venv/bin/python -m lab.run --help

demo:
	bash scripts/demo.sh

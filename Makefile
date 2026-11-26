# Single-command workflows. `make dev` runs backend + frontend with hot reload.
SHELL := /bin/bash
BACKEND := backend
FRONTEND := frontend
VENV := $(BACKEND)/.venv
PY := $(VENV)/bin

.PHONY: help install dev backend frontend test test-backend test-frontend lint up down clean-data

help:
	@echo "make install   - install backend (uv) and frontend (npm) dependencies"
	@echo "make dev       - run API on :8000 and UI on :5173 (hot reload)"
	@echo "make test      - run backend and frontend tests"
	@echo "make lint      - ruff + mypy + tsc"
	@echo "make up/down   - start/stop with docker compose (UI on http://localhost:8080)"
	@echo "make clean-data- delete local database and uploaded resumes"

install: .env
	cd $(BACKEND) && uv sync
	cd $(FRONTEND) && npm install

.env:
	cp .env.example .env
	@echo "Created .env from .env.example — fill in your API keys."

dev: install
	@trap 'kill 0' EXIT INT TERM; \
	$(MAKE) --no-print-directory backend & \
	$(MAKE) --no-print-directory frontend & \
	wait

backend:
	cd $(BACKEND) && .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload

frontend:
	cd $(FRONTEND) && npm run dev

test: test-backend test-frontend

test-backend:
	cd $(BACKEND) && .venv/bin/pytest -q

test-frontend:
	cd $(FRONTEND) && npm test

lint:
	cd $(BACKEND) && .venv/bin/ruff check app tests && .venv/bin/mypy app
	cd $(FRONTEND) && npm run typecheck

up: .env
	docker compose up --build

down:
	docker compose down

clean-data:
	rm -rf data/app.db data/uploads

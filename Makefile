# Tareas de companion-api. Cada receta empieza con un tabulador.
#   make instalar   prepara el entorno de Python y los hooks
#   make up         levanta PostgreSQL y Redis con Docker
#   make migrate    crea la base si falta, aplica las migraciones y carga los permisos
#   make run        arranca la API en http://localhost:8000
#   make check      lint, tipos y pruebas: lo que debe pasar antes de un commit
ENTORNO ?= dev
ARCHIVO_ENV := .env.$(ENTORNO)
PYTHON := uv run --env-file $(ARCHIVO_ENV)
COMPOSE := docker compose --env-file $(ARCHIVO_ENV) -f docker/docker-compose.yml

.PHONY: instalar up down migrate revertir run worker test lint format openapi check

instalar:
	uv sync
	uv run pre-commit install

up:
	$(COMPOSE) up -d --wait

down:
	$(COMPOSE) down

migrate:
	$(PYTHON) python manage.py dbsetup
	$(PYTHON) python manage.py dbmigrate
	$(PYTHON) python manage.py sync_permissions

# Deshace la última migración. Elimina sus tablas y sus datos.
revertir:
	$(PYTHON) python manage.py dbmigrate --revertir --confirmar

run:
	$(PYTHON) python manage.py runserver 0.0.0.0:8000

worker:
	$(PYTHON) celery -A config worker --beat --loglevel info

test:
	$(PYTHON) pytest

lint:
	uv run ruff check .
	uv run ruff format --check .
	$(PYTHON) mypy .

format:
	uv run ruff check --fix .
	uv run ruff format .

openapi:
	$(PYTHON) python manage.py spectacular --file docs/openapi.yaml --validate

check: lint test

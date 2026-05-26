.PHONY: dev api web worker infra-up infra-down migrate db-seed test install clean

# Default variables
API_DIR    := apps/api
WEB_DIR    := apps/web
INFRA_DIR  := infra
VENV_NAME  := .venv
PYTHON     := $(VENV_NAME)/bin/python
PIP        := $(VENV_NAME)/bin/pip
UVICORN    := $(VENV_NAME)/bin/uvicorn
CELERY     := $(VENV_NAME)/bin/celery

# --- Install ---
install: install-api install-web

install-api:
	@if [ ! -d "$(API_DIR)/$(VENV_NAME)" ]; then \
		echo "Creating Python virtual environment..."; \
		cd $(API_DIR) && python3 -m venv $(VENV_NAME); \
	fi
	@echo "Installing Python dependencies..."
	cd $(API_DIR) && $(PIP) install -r requirements.txt

install-web:
	@echo "Installing Node.js dependencies..."
	cd $(WEB_DIR) && npm install

# --- Development ---
dev:
	@echo "Starting all services..."
	@make infra-up
	@echo "Starting API and Web servers..."
	@make api & make web & wait

api:
	@echo "Starting FastAPI server..."
	cd $(API_DIR) && $(UVICORN) app.main:app --reload --host $${API_HOST:-0.0.0.0} --port $${API_PORT:-8000}

web:
	@echo "Starting Next.js dev server..."
	cd $(WEB_DIR) && npm run dev

worker:
	@echo "Starting Celery worker..."
	cd $(API_DIR) && $(CELERY) -A app.worker worker --loglevel=info

# --- Infrastructure ---
infra-up:
	@echo "Starting infrastructure services..."
	cd $(INFRA_DIR) && docker compose up -d
	@echo "Waiting for services to be healthy..."
	@sleep 2

infra-down:
	@echo "Stopping infrastructure services..."
	cd $(INFRA_DIR) && docker compose down

# --- Database ---
migrate:
	@echo "Running database migrations..."
	cd $(API_DIR) && $(PYTHON) -m alembic upgrade head

db-seed:
	@echo "Seeding database with demo data..."
	cd $(API_DIR) && PYTHONPATH=. $(PYTHON) scripts/seed.py

# --- Testing ---
test:
	@echo "Running tests..."
	cd $(API_DIR) && $(PYTHON) -m pytest

# --- Cleanup ---
clean:
	@echo "Cleaning up..."
	rm -rf $(API_DIR)/.venv
	rm -rf $(WEB_DIR)/node_modules
	rm -rf $(WEB_DIR)/.next
	cd $(INFRA_DIR) && docker compose down -v

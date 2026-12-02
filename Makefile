.PHONY: help install run migrate test lint check demo expire lock audit security db

# Local development default; production sets DJANGO_DEBUG=0 (settings are secure-by-default).
export DJANGO_DEBUG ?= 1

help:  ## Show this help
	@grep -E '^[a-z-]+:.*##' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-10s %s\n", $$1, $$2}'

install:  ## Install dependencies
	pip install -r requirements.txt

migrate:  ## Apply database migrations
	python manage.py migrate

run: migrate  ## Start the development server
	python manage.py runserver

db:  ## Start a local PostgreSQL in Docker (matches .env.example)
	docker compose up -d db

test:  ## Run the test suite (needs PostgreSQL, see README)
	python manage.py test

security:  ## Deployment check with production settings (HTTPS on) and dependency audit
	DJANGO_DEBUG=0 DJANGO_HTTPS=1 DJANGO_BEHIND_HTTPS_PROXY=1 DJANGO_SECRET_KEY=$$(python -c "import secrets;print(secrets.token_urlsafe(60))") python manage.py check --deploy --fail-level WARNING
	pip-audit -r requirements.txt

lint:  ## Static checks (needs: pip install ruff)
	ruff check .

check:  ## Django system check + make sure no migration is missing
	python manage.py check
	python manage.py makemigrations --check --dry-run

demo:  ## Load a demo catalogue, customers, orders and reviews (development only)
	python manage.py seed_nova_demo_data

expire:  ## Cancel unpaid orders older than 30 minutes and release stock
	python manage.py expire_unpaid_orders --minutes 30

lock:  ## Pin exact dependency versions with hashes (needs: pip install pip-tools)
	pip-compile --generate-hashes --strip-extras -o requirements.lock requirements.txt

audit:  ## Check dependencies for known vulnerabilities (needs: pip install pip-audit)
	pip-audit -r requirements.txt

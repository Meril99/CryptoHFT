# =============================================================================
# Makefile — Crypto HFT Bot
# =============================================================================

.PHONY: help build run stop logs test lint cpp clean

COMPOSE := docker compose

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | \
		awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-15s\033[0m %s\n", $$1, $$2}'

# ── Docker ──────────────────────────────────────────────────────────────────

build: ## Build Docker image (multi-stage with C++ order book)
	$(COMPOSE) build

run: ## Start paper trading (detached)
	$(COMPOSE) up -d bot-paper

run-live: ## Start live trading (detached)
	$(COMPOSE) --profile live up -d bot-live

stop: ## Stop all services
	$(COMPOSE) --profile live down

logs: ## Follow paper trading logs
	$(COMPOSE) logs -f bot-paper

# ── Development ─────────────────────────────────────────────────────────────

test: ## Run unit tests
	pytest tests/ -v --tb=short

lint: ## Run flake8 linter
	flake8 src/ tests/

cpp: ## Build C++ order book extension
	python setup.py build_ext --inplace

install: ## Install dependencies locally
	pip install -e ".[dev]"

clean: ## Remove containers, build artifacts
	$(COMPOSE) --profile live down -v --rmi local
	rm -rf build/ dist/ *.egg-info/
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true

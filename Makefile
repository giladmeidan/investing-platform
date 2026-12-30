# `make verify` is the gate: CI runs exactly this. `make` lists the rest.
UV := uv run --locked
PNPM := pnpm exec

.DEFAULT_GOAL := help
.PHONY: help setup verify format format-check lint types test tasks private secrets board

help: ## Show this list
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | sed -E 's/^([a-z-]+):.*## /  \1: /'

setup: ## Install the pinned tools and the commit hook; safe to repeat
	@bash scripts/setup.sh

verify: ## Run every check, stop at the first failure
	@bash scripts/verify.sh

format: ## Put the code in the standard format
	$(UV) ruff check --config ruff.toml --fix-only --quiet .
	$(UV) ruff format --config ruff.toml .
	$(PNPM) prettier --config prettier.config.mjs --no-editorconfig --write --log-level warn .

format-check: ## Is the code in the standard format?
	$(UV) ruff format --config ruff.toml --check .
	$(PNPM) prettier --config prettier.config.mjs --no-editorconfig --check .

# The settings files are named on purpose: a settings block hidden in pyproject.toml,
# package.json or a subfolder then changes nothing.
lint: ## Look for mistakes in the code
	$(UV) ruff check --config ruff.toml .
	$(PNPM) eslint --config eslint.config.mjs --max-warnings 0 .

types: ## Check the types
	$(UV) mypy --config-file mypy.ini
	$(PNPM) tsc -p apps/web/tsconfig.json

test: ## Run the unit tests, without network
	$(UV) pytest -c pytest.ini -q
	cd apps/web && $(PNPM) vitest run --config vitest.config.ts

tasks: ## Are the task files valid?
	$(UV) python scripts/tasks.py check

private: ## Is a private file tracked by git?
	$(UV) python scripts/private_files.py

secrets: ## Look for keys in the history and in changes not committed yet
	@bash scripts/secrets.sh

board: ## Open and done tasks
	@$(UV) python scripts/tasks.py board

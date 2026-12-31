# `make verify` is the gate: CI runs exactly this. `make` lists the rest.
UV := uv run --locked
PNPM := pnpm exec
# A proxy on this computer would let a test out past the network block. conftest.py does the same.
WITHOUT_PROXY := env -u HTTP_PROXY -u HTTPS_PROXY -u ALL_PROXY -u http_proxy -u https_proxy \
	-u all_proxy -u NODE_USE_ENV_PROXY

RECORDING := apps/api/tests/recordings/ai-check.json
BASELINE := apps/api/evals/baseline.json
ASK_BASELINE := apps/api/evals/ask_baseline.json
IDEAS = apps/api/evals/ideas-$(PART).json
SCOUT = apps/api/evals/scout-$(PART).json
MISSED = apps/api/evals/ideas-$(PART).missed.json

.DEFAULT_GOAL := help
.PHONY: help setup start stop refresh ai-check ai-record eval eval-baseline verify format format-check lint types test tasks private secrets board
.PHONY: api-types api-types-check test-database build journey eval-ask eval-ask-baseline eval-ideas eval-ideas-baseline eval-ideas-again eval-scout eval-scout-baseline

help: ## Show this list
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | sed -E 's/^([a-z-]+):.*## /  \1: /'

setup: ## Install the pinned tools and the commit hook; safe to repeat
	@bash scripts/setup.sh

start: ## Start the app, and say where it is
	@bash scripts/start.sh

stop: ## Stop the app; the data stays
	docker compose down

refresh: ## Read the reports, announcements, prices and news of every company on the list again
	@docker compose exec -T api python -m floor.refresh

ai-check: ## Make one tiny real AI call, for under 1 cent, and say what it cost
	@docker compose exec -T api python -m floor.ai_check

ai-record: ## The same call, kept as the recording that the tests replay
	@mkdir -p $(dir $(RECORDING))
	@docker compose exec -T api python -m floor.ai_check --record > $(RECORDING).new \
		&& mv $(RECORDING).new $(RECORDING) || { rm -f $(RECORDING).new; exit 1; }

eval: ## Try our questions on the real models against the baseline; costs a few cents
	@docker compose exec -T api python -m floor.evals $(if $(CHECKER),--checker $(CHECKER) $(TEXTS))

eval-baseline: ## The same, kept as the new baseline with the answers that the tests replay
	@docker compose exec -T api python -m floor.evals --record > $(BASELINE).new \
		&& mv $(BASELINE).new $(BASELINE) || { rm -f $(BASELINE).new; exit 1; }

eval-ideas: ## The same for ideas, one PART at a time: weak, flaw-1, flaw-2, sound-1, sound-2, revision-1, revision-2, other
	@docker compose exec -T api python -m floor.agents.ideas.evals $(PART)

eval-ideas-baseline: ## The same, kept as the baseline of that PART, or beside it when a mark is missed
	@docker compose exec -T api python -m floor.agents.ideas.evals --record $(PART) > $(IDEAS).new \
		&& mv $(IDEAS).new $(IDEAS) || { test -s $(IDEAS).new && mv $(IDEAS).new $(MISSED) || rm -f $(IDEAS).new; exit 1; }

eval-ideas-again: ## Try a corrected check on the answers of a PART that missed a mark, for nothing
	@cd apps/api && uv run --locked python -m tests.ideas_again $(PART)

eval-ask: ## Try invented questions to the floor on the real models; costs up to 50 cents
	@docker compose exec -T api python -m floor.agents.ask.evals

eval-ask-baseline: ## The same, kept as the baseline that the tests replay
	@docker compose exec -T api python -m floor.agents.ask.evals --record > $(ASK_BASELINE).new \
		&& mv $(ASK_BASELINE).new $(ASK_BASELINE) || { rm -f $(ASK_BASELINE).new; exit 1; }

eval-scout: ## Try invented weeks on the scout, one PART at a time: obvious, quiet
	@docker compose exec -T api python -m floor.agents.scout.evals $(PART)

eval-scout-baseline: ## The same, kept as the baseline of that PART, or beside it when a mark is missed
	@docker compose exec -T api python -m floor.agents.scout.evals --record $(PART) > $(SCOUT).new \
		&& mv $(SCOUT).new $(SCOUT) || { test -s $(SCOUT).new && mv $(SCOUT).new $(SCOUT:.json=.missed.json) || rm -f $(SCOUT).new; exit 1; }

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
	@# land_check.py and tasks.py also run with the Python of a Mac, 3.9.
	uv run --no-project --python 3.9 python -c 'import sys; sys.path[:0] = ["scripts"]; import land_check'

test: ## Run the unit tests, without network
	$(UV) pytest -c pytest.ini -q -m "not database"
	$(WITHOUT_PROXY) $(PNPM) vitest run --root apps/web --config vitest.config.ts

test-database: ## Run the tests that need a real PostgreSQL
	bash scripts/test_stack.sh database db $(UV) pytest -c pytest.ini -q -m database

api-types: ## Make the web app's types from the API
	@bash scripts/api_types.sh write

api-types-check: ## Are those types up to date?
	@bash scripts/api_types.sh check

build: ## Build the app, as `make start` runs it
	docker compose build --quiet

journey: build ## Go through the built app in a real browser
	$(WITHOUT_PROXY) bash scripts/test_stack.sh journey "api web" \
		$(PNPM) playwright test --config apps/web/playwright.config.ts

tasks: ## Are the task files valid?
	$(UV) python scripts/tasks.py check

private: ## Is a private file tracked by git?
	$(UV) python scripts/private_files.py

secrets: ## Look for keys in the history and in the files as they are now
	@bash scripts/secrets.sh

board: ## Open and done tasks
	@$(UV) python scripts/tasks.py board

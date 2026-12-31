#!/usr/bin/env bash
# Runs a command beside a second, throw-away copy of the app (compose.yaml), never the owner's:
#   scripts/test_stack.sh NAME "SERVICES" COMMAND...
# It has its own name, ports and empty database, uses the example list, and is removed at the end.
set -euo pipefail
cd "$(dirname "$0")/.."
name=research-floor-test-$1 services=$2
shift 2

docker info >/dev/null 2>&1 || { echo "Docker is not running. Start Docker Desktop, then try again." >&2; exit 1; }

export COMPANIES_FILE=config/companies.example.yaml
export FLOOR_DB_PORT=${TEST_DB_PORT:-55439} FLOOR_API_PORT=${TEST_API_PORT:-8109}
export FLOOR_WEB_PORT=${TEST_WEB_PORT:-3109}
# Never the SEC: the answers come from files, and no contact address gets in.
export SEC_CONTACT= FLOOR_SEC_SAMPLES=/app/samples
# Nor Yahoo or any news site: the prices and the news are made up.
export FLOOR_PRICES_INVENTED=true FLOOR_NEWS_INVENTED=true
# Nor Anthropic: no key gets in, whatever .env holds, and the model is made up.
export FLOOR_AI_INVENTED=true FLOOR_ANTHROPIC_API_KEY=
export FLOOR_AI_MONTH_USD=7 FLOOR_AI_TEST_MONTH_USD=3 FLOOR_AI_ONE_RUN_USD=0.50 FLOOR_SCOUT_MONTH_USD=5
# No daily run before a test turns it on, and nothing that comes back by itself.
export FLOOR_DAILY_ON=false FLOOR_DAILY_HOUR_UTC=4 FLOOR_RESTART=no
export FLOOR_STATUS_EVERY_MS=500 FLOOR_DATABASE_CONNECT_SECONDS=1 FLOOR_API_TIMEOUT_MS=8000
export TEST_DATABASE_URL="postgresql+psycopg://floor:floor@127.0.0.1:$FLOOR_DB_PORT/floor"
export TEST_WEB_URL="http://127.0.0.1:$FLOOR_WEB_PORT"
export TEST_COMPOSE="docker compose --progress quiet --file compose.yaml --project-name $name"

clean_up() { $TEST_COMPOSE down --volumes --timeout 1 >/dev/null 2>&1; }
trap clean_up EXIT
clean_up || true

$TEST_COMPOSE up --detach --wait db
if [ "$services" != db ]; then
  $TEST_COMPOSE run --rm --no-deps api python -m floor.prepare
  # shellcheck disable=SC2086 # a list of names
  $TEST_COMPOSE up --detach --wait $services || { $TEST_COMPOSE logs --tail 40; exit 1; }
fi
"$@"

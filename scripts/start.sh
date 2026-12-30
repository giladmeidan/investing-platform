#!/usr/bin/env bash
# Starts the app, and says where it is.
set -euo pipefail
cd "$(dirname "$0")/.."

command -v docker >/dev/null || { echo "Docker is missing. Install Docker Desktop: https://docs.docker.com/desktop/" >&2; exit 1; }
docker info >/dev/null 2>&1 || { echo "Docker is not running. Open Docker Desktop, wait until it says it is running, then try again." >&2; exit 1; }

port_hint="If a port above is already in use, choose another in .env (see .env.example)."
compose() { docker compose --progress quiet "$@"; }

echo "Building the app. The first time takes a few minutes."
compose build
if ! compose up --detach --wait db; then
  echo "Not started. $port_hint" >&2
  exit 1
fi

# Checks the company list, updates the database and takes the list in. A mistake stops here.
if ! compose run --rm --no-deps api python -m floor.prepare; then
  echo "Not started, and nothing was changed. Correct the problem above, then run: make start" >&2
  exit 1
fi

if ! compose up --detach --wait api web; then
  echo "Not started. $port_hint What the app said last:" >&2
  compose logs --tail 20 api web >&2
  exit 1
fi
echo
echo "The Research Floor is open at http://$(compose port web 3000)"
echo "To stop it: make stop"

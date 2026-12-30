#!/usr/bin/env bash
# The web app's types, made from the API. `api_types.sh write` updates them, `check` compares.
set -euo pipefail
cd "$(dirname "$0")/.."
file=apps/web/lib/api-types.ts
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

PYTHONPATH=apps/api uv run --locked python -m floor.openapi >"$work/openapi.json"
pnpm exec openapi-typescript "$work/openapi.json" --output "$work/made.ts" >/dev/null
pnpm exec prettier --config prettier.config.mjs --no-editorconfig --stdin-filepath made.ts \
  <"$work/made.ts" >"$work/api-types.ts"

if [ "$1" = write ]; then
  cp "$work/api-types.ts" "$file"
elif ! diff -u "$file" "$work/api-types.ts"; then
  echo "api-types: $file is out of date. Run: make api-types" >&2
  exit 1
fi

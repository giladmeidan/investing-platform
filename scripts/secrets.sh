#!/usr/bin/env bash
# Looks for keys in every commit, then in the changes that are not committed yet.
set -euo pipefail
cd "$(dirname "$0")/.."
gitleaks=.tools/gitleaks

[ -x "$gitleaks" ] || { echo "secrets: gitleaks is missing, run: make setup" >&2; exit 1; }
if [ "$(git rev-parse --is-shallow-repository)" != "false" ]; then
  echo "secrets: this clone has no full history to scan, run: git fetch --unshallow" >&2
  exit 1
fi
"$gitleaks" git --redact --no-banner --verbose .
git diff HEAD | "$gitleaks" stdin --redact --no-banner --verbose

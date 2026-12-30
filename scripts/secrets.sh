#!/usr/bin/env bash
# Looks for keys in every commit of this branch, then in the files as they are now.
set -euo pipefail
cd "$(dirname "$0")/.."
gitleaks=.tools/gitleaks

[ -x "$gitleaks" ] || { echo "secrets: gitleaks is missing, run: make setup" >&2; exit 1; }
if [ "$(git rev-parse --is-shallow-repository)" != "false" ]; then
  echo "secrets: this clone has no full history to scan, run: git fetch --unshallow" >&2
  exit 1
fi
scan=(--redact --no-banner --verbose --ignore-gitleaks-allow)

# The history of this branch. --text and -m: also files marked as binary, and merge commits.
"$gitleaks" git "${scan[@]}" --log-opts="--text -m HEAD" .

# The files as they are now, also those not added to git yet. Ignored files (.env) stay out.
copy=$(mktemp -d)
trap 'rm -rf "$copy"' EXIT
git ls-files -z --cached --others --exclude-standard |
  while IFS= read -r -d '' file; do [ ! -f "$file" ] || printf '%s\0' "$file"; done |
  tar --null -T - -cf - | tar -xf - -C "$copy"
(cd "$copy" && "$OLDPWD/$gitleaks" dir "${scan[@]}" .)

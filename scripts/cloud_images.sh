#!/usr/bin/env bash
# Cloud machines only: eval "$(bash scripts/cloud_images.sh)"
# Their proxy signs with its own certificate, which a build inside Docker does not know. This
# makes local copies of the pinned base images that trust it, and tells Compose to build on those.
# Nothing in the repository changes, and a laptop or GitHub never needs it.
set -euo pipefail
cd "$(dirname "$0")/.."
certificate=${SSL_CERT_FILE:-$HOME/.ccr/ca-bundle.crt}
[ "${CLAUDE_CODE_REMOTE:-}" = true ] || { echo "cloud_images: this is not a cloud machine" >&2; exit 1; }

work=$HOME/.cache/research-floor-cloud
mkdir -p "$work"
cp "$certificate" "$work/ca.crt"
echo "services:" >"$work/compose.yaml"
for app in api web; do
  base=$(sed -n 's/^FROM \([^ ]*@sha256:[0-9a-f]*\).*/\1/p' "apps/$app/Dockerfile" | head -n 1)
  printf 'FROM %s\nCOPY ca.crt /ca.crt\nENV SSL_CERT_FILE=/ca.crt PIP_CERT=/ca.crt NODE_EXTRA_CA_CERTS=/ca.crt\n' "$base" |
    docker build --quiet --tag "research-floor-cloud-$app" --file - "$work" >&2
  printf '  %s: { build: { additional_contexts: { "%s": "docker-image://research-floor-cloud-%s" } } }\n' \
    "$app" "$base" "$app" >>"$work/compose.yaml"
done
echo "export COMPOSE_FILE=compose.yaml:$work/compose.yaml"

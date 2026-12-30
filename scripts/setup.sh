#!/usr/bin/env bash
# Installs everything `make verify` needs, at pinned versions. Safe to repeat.
set -euo pipefail
cd "$(dirname "$0")/.."

need() { command -v "$1" >/dev/null || { echo "setup: $1 is missing. $2" >&2; exit 1; }; }
need git "Install git."
need curl "Install curl."
need uv "See https://docs.astral.sh/uv/getting-started/installation/"
need docker "Install Docker Desktop: https://docs.docker.com/desktop/"
need node "Install Node $(cat .nvmrc) (nvm install)."
need pnpm "Run: npm install -g pnpm"
case "$(node --version)" in
  "v$(cat .nvmrc)."*) ;;
  *) echo "setup: Node $(cat .nvmrc) is needed, this is $(node --version). Run: nvm use" >&2; exit 1 ;;
esac

uv sync --locked
uv python install 3.9 # the Python of a Mac, see `make types`
pnpm install --frozen-lockfile
pnpm exec playwright install chromium # for `make journey`; does nothing when it is there

# gitleaks has no package for uv or pnpm. The checksums are from the release's own list,
# written here so that a replaced download fails.
version=8.30.1
case "$(uname -s)-$(uname -m)" in
  Darwin-arm64) build=darwin_arm64 sum=b40ab0ae55c505963e365f271a8d3846efbc170aa17f2607f13df610a9aeb6a5 ;;
  Darwin-x86_64) build=darwin_x64 sum=dfe101a4db2255fc85120ac7f3d25e4342c3c20cf749f2c20a18081af1952709 ;;
  Linux-x86_64) build=linux_x64 sum=551f6fc83ea457d62a0d98237cbad105af8d557003051f41f3e7ca7b3f2470eb ;;
  Linux-aarch64) build=linux_arm64 sum=e4a487ee7ccd7d3a7f7ec08657610aa3606637dab924210b3aee62570fb4b080 ;;
  *) echo "setup: no pinned gitleaks for this computer" >&2; exit 1 ;;
esac
if [ "$(.tools/gitleaks version 2>/dev/null || true)" != "$version" ]; then
  tmp=$(mktemp -d)
  trap 'rm -rf "$tmp"' EXIT
  curl -fsSL -o "$tmp/gitleaks.tar.gz" \
    "https://github.com/gitleaks/gitleaks/releases/download/v$version/gitleaks_${version}_$build.tar.gz"
  got=$(uv run --locked python -c 'import hashlib,sys; print(hashlib.sha256(open(sys.argv[1],"rb").read()).hexdigest())' "$tmp/gitleaks.tar.gz")
  [ "$got" = "$sum" ] || { echo "setup: the gitleaks download does not match its checksum" >&2; exit 1; }
  mkdir -p .tools
  tar -xzf "$tmp/gitleaks.tar.gz" -C .tools gitleaks
fi

uv run --locked pre-commit install
echo "Ready. Run: make verify"

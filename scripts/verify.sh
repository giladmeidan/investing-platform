#!/usr/bin/env bash
# The gate. Runs each check in order and stops at the first one that fails.
set -u
cd "$(dirname "$0")/.." || exit 1
# `make -i verify` or `make -n verify` must not turn a failure into a pass.
unset MAKEFLAGS MFLAGS GNUMAKEFLAGS

for check in format-check lint types test tasks private secrets; do
  echo "== $check"
  if ! make --no-print-directory "$check"; then
    echo "RESULT: fail ($check)"
    exit 1
  fi
done
echo "RESULT: pass"

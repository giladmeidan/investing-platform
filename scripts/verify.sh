#!/usr/bin/env bash
# The gate. Runs each check in order and stops at the first one that fails.
set -u
cd "$(dirname "$0")/.." || exit 1
# `make -i verify` or `make -n verify` must not turn a failure into a pass.
unset MAKEFLAGS MFLAGS GNUMAKEFLAGS

# `-f`: a GNUmakefile would otherwise take the place of our Makefile.
for check in format-check lint types api-types-check test tasks private secrets test-database build journey; do
  echo "== $check"
  if ! make -f Makefile --no-print-directory "$check"; then
    echo "RESULT: fail ($check)"
    exit 1
  fi
done
echo "RESULT: pass"

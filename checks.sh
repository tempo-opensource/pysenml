#!/usr/bin/env bash
set -euo pipefail

run_check() {
  echo
  echo "Running: $*"
  "$@"
}

run_check black .
run_check ruff check --fix .
run_check pylint --errors-only .
run_check pylint --fail-under=8 .

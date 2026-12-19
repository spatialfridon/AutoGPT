#!/usr/bin/env bash
# Test command for people, the Claude Code agents and the `tests` CI check.
#
# First run only:  pip install -r requirements-dev.txt
# Usage:           ./run-tests.sh [extra pytest arguments]
set -euo pipefail
cd "$(dirname "$0")"
exec python -m pytest tests -p no:cacheprovider "$@"

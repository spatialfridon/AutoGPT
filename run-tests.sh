#!/usr/bin/env bash
# Test command for the Claude Code agents and the `tests` CI check.
# Runs the offline unit tests of the AutoGPT agent (autogpts/autogpt).
#
# First run only:  cd autogpts/autogpt && poetry install
# Usage:           ./run-tests.sh [extra pytest arguments]
set -euo pipefail
cd "$(dirname "$0")/autogpts/autogpt"

# Unit tests replay recorded API calls, so a placeholder key is enough.
# Never put a real key here.
export OPENAI_API_KEY="${OPENAI_API_KEY:-sk-dummy}"
export CI=true
export PLAIN_OUTPUT=True

# Two tests depend on outside websites that no longer answer, so they fail
# regardless of any change. QA is asked to replace them with mocked versions:
#   test_scan_plugins_openai          -> weathergpt.vercel.app plugin manifest
#   test_get_latest_bulletin_no_file  -> upstream BULLETIN.md was moved (404)
exec poetry run pytest tests/unit -p no:cacheprovider \
  --deselect tests/unit/test_plugins.py::test_scan_plugins_openai \
  --deselect tests/unit/test_utils.py::test_get_latest_bulletin_no_file \
  "$@"

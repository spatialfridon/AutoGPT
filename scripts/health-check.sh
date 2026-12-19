#!/usr/bin/env bash
# Usage: ./scripts/health-check.sh
# Checks the agent environment: Python 3.10, Poetry, `import autogpt`, and one
# fast offline unit test file. Prints one summary line; exits 0 if all pass,
# 1 if any check fails. Details of a failed check go to stderr.
# First run only: cd autogpts/autogpt && poetry install --without benchmark
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
AGENT_DIR="$ROOT/autogpts/autogpt"
TEST_FILE="tests/unit/test_url_validation.py"
PYTHON="${PYTHON:-python3}"

# Placeholder values only; never a real key.
export OPENAI_API_KEY="${OPENAI_API_KEY:-sk-dummy}"
export CI="${CI:-true}"
export PLAIN_OUTPUT="${PLAIN_OUTPUT:-True}"

LOG="$(mktemp)"
trap 'rm -f "$LOG"' EXIT

passed=()
failed=()

# check NAME COMMAND...: run COMMAND, record NAME as passed or failed.
check() {
  local name="$1"
  shift
  if "$@" >"$LOG" 2>&1; then
    passed+=("$name")
  else
    failed+=("$name")
    echo "--- FAIL: $name ---" >&2
    cat "$LOG" >&2
  fi
}

python_310() {
  "$PYTHON" -c 'import sys; print(sys.version); sys.exit(sys.version_info[:2] != (3, 10))'
}

poetry_available() {
  poetry --version
}

autogpt_imports() (
  cd "$AGENT_DIR" && poetry run python -c 'import autogpt; print(autogpt.__file__)'
)

unit_test_passes() (
  cd "$AGENT_DIR" && poetry run pytest "$TEST_FILE" -q -p no:cacheprovider
)

check python3.10 python_310
check poetry poetry_available
check autogpt-import autogpt_imports
check unit-test unit_test_passes

total=$((${#passed[@]} + ${#failed[@]}))
if [ "${#failed[@]}" -eq 0 ]; then
  echo "health-check: OK (${#passed[@]}/$total passed: ${passed[*]})"
  exit 0
fi
echo "health-check: FAILED (${#failed[@]}/$total failed: ${failed[*]})"
exit 1

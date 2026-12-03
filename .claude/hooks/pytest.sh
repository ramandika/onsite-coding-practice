#!/bin/bash
# PostToolUse hook: run pytest in Docker after Claude writes/edits a .py file.
# Blocking — exit 2 feeds pytest output back to Claude when tests fail.
set -u

cd "${CLAUDE_PROJECT_DIR:-$(pwd)}" || exit 0

# Only react to .py edits
f="$(jq -r '.tool_input.file_path // empty' 2>/dev/null)"
case "$f" in
  *.py) ;;
  *) exit 0 ;;
esac

# Build (cached) and run tests; app code comes from the mounted project dir
if ! out="$(docker run --rm -v "$PWD":/app -w /app qwello-exam-test 2>&1)"; then
  # Image may be missing/stale — rebuild once and retry
  docker build -t qwello-exam-test . >/dev/null 2>&1 || true
  if ! out="$(docker run --rm -v "$PWD":/app -w /app qwello-exam-test 2>&1)"; then
    printf '%s\n' "$out" | tail -20
    exit 2
  fi
fi

printf '%s\n' "$out" | tail -20
exit 0

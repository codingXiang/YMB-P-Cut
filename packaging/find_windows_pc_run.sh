#!/usr/bin/env bash
# Decide whether a v* tag push can publish from the windows-pc build of the
# same commit instead of compiling the portable zips again.
set -euo pipefail

emit() {
  if [[ -n "${GITHUB_OUTPUT:-}" ]]; then
    printf '%s=%s\n' "$1" "$2" >> "$GITHUB_OUTPUT"
  fi
  printf '%s=%s\n' "$1" "$2"
}

finish_reuse() {
  local reuse="$1"
  local run_id="${2:-}"
  emit reuse "$reuse"
  emit run_id "$run_id"
  exit 0
}

if [[ "${GITHUB_EVENT_NAME:-}" != "push" || "${GITHUB_REF:-}" != refs/tags/v* ]]; then
  finish_reuse false
fi

: "${GITHUB_SHA:?}"
: "${GITHUB_REPOSITORY:?}"

appear_seconds="${WAIT_FOR_APPEAR_SECONDS:-180}"
poll_seconds="${POLL_SECONDS:-20}"
max_wait_seconds="${MAX_WAIT_SECONDS:-10800}"
self_id="${GITHUB_RUN_ID:-0}"

api() {
  gh api -H "Accept: application/vnd.github+json" "$1"
}

latest_matching_run() {
  local json
  if ! json="$(api "/repos/${GITHUB_REPOSITORY}/actions/workflows/portable-windows.yml/runs?head_sha=${GITHUB_SHA}&event=push&branch=windows-pc&per_page=20")"; then
    echo "could not list workflow runs" >&2
    return 2
  fi
  printf '%s' "$json" | jq -r \
    --arg sha "$GITHUB_SHA" \
    --arg self "$self_id" \
    '[.workflow_runs[]
      | select(.head_sha == $sha and .event == "push" and .head_branch == "windows-pc" and (.id | tostring) != $self)
    ] | sort_by(.created_at) | reverse | .[0]
      | if . == null then "" else "\(.id)\t\(.status)\t\(.conclusion // "")" end'
}

run_state() {
  local json
  if ! json="$(api "/repos/${GITHUB_REPOSITORY}/actions/runs/$1")"; then
    echo "could not read workflow run $1" >&2
    return 2
  fi
  printf '%s' "$json" | jq -r '"\(.status)\t\(.conclusion // "")"'
}

active_status() {
  case "$1" in
    queued|in_progress|waiting|requested|pending) return 0 ;;
    *) return 1 ;;
  esac
}

deadline=$((SECONDS + appear_seconds))
found=""
while true; do
  if found="$(latest_matching_run)"; then
    if [[ -n "$found" ]]; then
      break
    fi
  else
    finish_reuse false
  fi
  if (( SECONDS >= deadline )); then
    echo "no windows-pc push run for ${GITHUB_SHA}; this tag run will build" >&2
    finish_reuse false
  fi
  sleep "$poll_seconds"
done

IFS=$'\t' read -r run_id status conclusion <<<"$found"
echo "windows-pc run ${run_id} is ${status} ${conclusion}" >&2
if [[ "${FIND_ONCE:-}" == "1" ]]; then
  printf 'found id=%s status=%s conclusion=%s\n' "$run_id" "$status" "$conclusion"
  exit 0
fi

wait_deadline=$((SECONDS + max_wait_seconds))
while active_status "$status"; do
  if (( SECONDS >= wait_deadline )); then
    echo "timed out waiting for windows-pc run ${run_id}; this tag run will build" >&2
    finish_reuse false
  fi
  sleep "$poll_seconds"
  if ! state="$(run_state "$run_id")"; then
    finish_reuse false
  fi
  IFS=$'\t' read -r status conclusion <<<"$state"
  echo "windows-pc run ${run_id} is ${status} ${conclusion}" >&2
done

if [[ "$status" == "completed" && "$conclusion" == "success" ]]; then
  echo "reusing artifacts from windows-pc run ${run_id}" >&2
  finish_reuse true "$run_id"
fi

echo "windows-pc run ${run_id} ended ${status} ${conclusion}; this tag run will build" >&2
finish_reuse false

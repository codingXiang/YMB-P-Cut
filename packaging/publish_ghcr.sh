#!/usr/bin/env bash
# Push the portable zips to GHCR. Pull requests must not run this script.
# A single layer is tried first. GHCR allows 10 GB per layer; if that push is
# rejected, the zip is split into 1.9 GB parts and pushed as one artifact.
set -euo pipefail

: "${GH_SHA:?}"
: "${GH_REF:?}"
: "${GH_REF_NAME:?}"
: "${GH_REPO:?}"

short="${GH_SHA:0:7}"
owner="${GH_REPO%%/*}"
owner="$(printf '%s' "$owner" | tr '[:upper:]' '[:lower:]')"
root="$(cd "$(dirname "$0")/.." && pwd)"

taglist_for_ref() {
  if [[ "$GH_REF" == "refs/heads/windows-pc" ]]; then
    printf '%s\n' "${short},windows-pc,latest"
    return 0
  fi
  if [[ "$GH_REF" == refs/tags/v* ]]; then
    if [[ "$GH_REF_NAME" == *-* ]]; then
      printf '%s\n' "${short},${GH_REF_NAME}"
    else
      printf '%s\n' "${short},${GH_REF_NAME},latest"
    fi
    return 0
  fi
  echo "Refusing to publish from ${GH_REF}" >&2
  return 1
}

if [[ "${1:-}" == "--print-tags" ]]; then
  taglist_for_ref
  exit 0
fi

cpu="$(find dist -type f -name 'YMB-P-Cut-Portable-windows-x64.zip' -print -quit)"
gpu="$(find dist -type f -name 'YMB-P-Cut-Portable-windows-x64-gpu.zip' -print -quit)"
if [[ -z "${cpu}" || -z "${gpu}" ]]; then
  echo "Portable zips were not downloaded into dist/" >&2
  exit 1
fi

size_rejected() {
  grep -Eqi 'too large|size limit|413|timed out|timeout|deadline|request entity too large|blob upload unknown|exceeds the maximum' <<<"$1"
}

push_files() {
  local image="$1"
  local taglist="$2"
  local title="$3"
  shift 3
  local args=(
    --no-tty
    --artifact-type application/vnd.ymb.p-cut.portable.v1+zip
    --annotation "org.opencontainers.image.source=https://github.com/${GH_REPO}"
    --annotation "org.opencontainers.image.revision=${GH_SHA}"
    --annotation "org.opencontainers.image.version=${GH_REF_NAME}"
  )
  if [[ -n "$title" ]]; then
    args+=(--annotation "org.opencontainers.image.title=${title}")
  fi
  oras push "${args[@]}" "${image}:${taglist}" "$@"
}

push_variant() {
  local variant="$1"
  local file="$2"
  local image="ghcr.io/${owner}/ymb-p-cut-portable-${variant}"
  local taglist
  taglist="$(taglist_for_ref)"
  local bytes
  bytes="$(wc -c < "$file" | tr -d ' ')"
  echo "Pushing ${image}:${taglist} (${bytes} bytes)"
  local log code
  set +e
  log="$(push_files "$image" "$taglist" "$(basename "$file")" "${file}:application/zip" 2>&1)"
  code=$?
  set -e
  printf '%s\n' "$log"
  if [[ "$code" -eq 0 ]]; then
    echo "PUBLISHED ${image}:${taglist}"
    return 0
  fi
  if ! size_rejected "$log"; then
    echo "oras push failed for a reason other than the layer limit" >&2
    return "$code"
  fi
  echo "Single-layer push was rejected. Splitting ${file}."
  local work="${root}/dist/oras-parts-${variant}"
  python3 "${root}/packaging/prepare_release_assets.py" \
    --export-parts "$file" --out "$work" --part-size 1900000000
  local files=()
  local part
  while IFS= read -r part; do
    files+=("${part}:application/octet-stream")
  done < <(find "$work" -type f | sort)
  push_files "$image" "$taglist" "" "${files[@]}"
  echo "PUBLISHED_SPLIT ${image}:${taglist}"
}

push_variant cpu "$cpu"
push_variant gpu "$gpu"

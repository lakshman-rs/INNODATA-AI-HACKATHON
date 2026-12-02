#!/bin/bash
set -euo pipefail

CLICK_ROOT="${CLICK_ROOT:-/app}"
PATCH_FILE="${CLICK_HOOK_PATCH:-$(dirname "$0")/implementation.patch}"

git -C "$CLICK_ROOT" apply --ignore-whitespace --check "$PATCH_FILE"
git -C "$CLICK_ROOT" apply --ignore-whitespace "$PATCH_FILE"

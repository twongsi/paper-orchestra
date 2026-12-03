#!/usr/bin/env bash
# Legacy: codex_review.sh FILE ROUND [REPORT_DIR]
# Bundle: codex_review.sh --manifest bundle.json --round 1 --report-dir review
set -euo pipefail
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
exec "${CODEX_REVIEW_PYTHON:-python3}" "$SCRIPT_DIR/codex_review.py" "$@"

#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
VERSION=v1
if [[ "${1:-}" == "--version" ]]; then
  VERSION="${2:-}"
  shift 2
fi
case "$VERSION" in
  v1|v2) ;;
  *) echo "Unsupported version: $VERSION" >&2; exit 2 ;;
esac
exec "${PYTHON:-python}" "$ROOT/versions/$VERSION/generation/run.py" "$@"

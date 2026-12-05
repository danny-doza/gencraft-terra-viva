#!/bin/bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
exec python3 scripts/pack.py build "${1:?Usage: ./release.sh 1.0.0}"

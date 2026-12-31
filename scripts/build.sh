#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

BLOOD_BIN="${BLOOD_BIN:-$(command -v blood || echo "$HOME/.blood/bin/blood")}"

mkdir -p target

echo "==> Locking, checking, linting, and testing bloodhound..."
"$BLOOD_BIN" pkg lock
"$BLOOD_BIN" check --all-errors
"$BLOOD_BIN" lint
"$BLOOD_BIN" test

echo "==> Building bloodhound native binary -> target/bloodhound..."
"$BLOOD_BIN" build bloodhound.main --opt 3 --lto thin -o target/bloodhound
ls -lh target/bloodhound

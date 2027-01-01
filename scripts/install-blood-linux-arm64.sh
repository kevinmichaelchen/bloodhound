#!/usr/bin/env bash
# The setup-blood action has no Linux arm64 build yet, the toolchain release does.
set -euo pipefail
VERSION=0.0.28
SHA256=657610f36a2c0b04148a651f2f1308f58ef304e11f2991a4b7e0ad2207db1bce
DIR="${1:-$HOME/blood-toolchain}"
TAR="$(mktemp)"
curl -fsSL --retry 3 -o "$TAR" "https://github.com/anomalyco/blood/releases/download/v${VERSION}/blood-${VERSION}-linux-arm64.tar.gz"
echo "$SHA256  $TAR" | sha256sum -c -
mkdir -p "$DIR"
tar -xzf "$TAR" -C "$DIR"
BIN="$(dirname "$(find "$DIR" -type f -name blood | head -1)")"
"$BIN/blood" --version
if [ -n "${GITHUB_PATH:-}" ]; then echo "$BIN" >> "$GITHUB_PATH"; fi

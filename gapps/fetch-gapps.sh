#!/bin/sh
set -eu
URL="https://github.com/MindTheGapps/12.1.0-arm64/releases/download/MindTheGapps-12.1.0-arm64-20231025_200924/MindTheGapps-12.1.0-arm64-20231025_200924.zip"
SHA="8df6bc0b19660ca1586f0a65d3c0eb21554d6bf65d78fd1cd94a30df457cdc70"
DEST="${1:-vendor/gapps/mtg-12.1}"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
curl -fsSL --retry 3 -o "$TMP/mtg.zip" "$URL"
echo "$SHA  $TMP/mtg.zip" | sha256sum -c -
mkdir -p "$DEST"
unzip -q "$TMP/mtg.zip" 'system/product/*' 'system/system_ext/*' -d "$DEST"

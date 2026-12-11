#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

if [[ ! -d downloads ]] || [[ -z "$(ls -A downloads/*.zip 2>/dev/null)" ]]; then
    echo "Error: No ZIP files found in downloads/. Run ./download.sh first." >&2
    exit 1
fi

mkdir -p unzipped

echo "Extracting HGT files from downloaded ZIPs..."

unzip -j -o -d unzipped "downloads/*.zip"

echo "Extraction complete. Run ./import.sh next."

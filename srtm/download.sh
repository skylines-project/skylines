#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

if [[ ! -f tiles.txt ]]; then
    echo "Error: tiles.txt not found" >&2
    exit 1
fi

mkdir -p downloads

echo "Downloading SRTM tiles from viewfinderpanoramas.org..."
echo "This may take several hours for the full dataset (~8 GB)."

wget -i tiles.txt -P downloads -c --quiet --show-progress

echo "Download complete. Run ./extract.sh next."

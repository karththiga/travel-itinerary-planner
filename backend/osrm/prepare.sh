#!/usr/bin/env bash
# Downloads the Sri Lanka OpenStreetMap extract and builds OSRM car and foot road networks (MLD).
# Usage: ./prepare.sh            (rerun with FORCE=1 to rebuild from a fresh download)
set -euo pipefail

cd "$(dirname "$0")"
IMAGE="${OSRM_IMAGE:-ghcr.io/project-osrm/osrm-backend:v5.27.1}"
EXTRACT_URL="${OSRM_EXTRACT_URL:-https://download.geofabrik.de/asia/sri-lanka-latest.osm.pbf}"
PBF="sri-lanka-latest.osm.pbf"

mkdir -p data/car data/foot
if [[ ! -f "data/$PBF" || "${FORCE:-0}" == "1" ]]; then
  echo "Downloading $EXTRACT_URL"
  curl -fL --output "data/$PBF" "$EXTRACT_URL"
fi

for profile in car foot; do
  cp "data/$PBF" "data/$profile/$PBF"
  docker run --rm -t -v "$PWD/data/$profile:/data" "$IMAGE" osrm-extract -p "/opt/$profile.lua" "/data/$PBF"
  docker run --rm -t -v "$PWD/data/$profile:/data" "$IMAGE" osrm-partition /data/sri-lanka-latest.osrm
  docker run --rm -t -v "$PWD/data/$profile:/data" "$IMAGE" osrm-customize /data/sri-lanka-latest.osrm
  rm "data/$profile/$PBF"
done
echo "Done. Start the servers with: docker compose up -d"

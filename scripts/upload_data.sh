#!/usr/bin/env bash
# Upload generated files to UC volumes. Usage: scripts/upload_data.sh <hub-profile> [portco-profile]
set -euo pipefail
HUB=${1:-hub}; PORTCO=${2:-$HUB}
OUT=$(dirname "$0")/../datagen/out
databricks fs cp -r --overwrite "$OUT/portco/alpen" dbfs:/Volumes/alpen_logistik/raw/files/ -p "$PORTCO" >/dev/null
databricks fs cp -r --overwrite "$OUT/portco/wisla" dbfs:/Volumes/wisla_dental/raw/files/ -p "$PORTCO" >/dev/null
databricks fs cp -r --overwrite "$OUT/reference" dbfs:/Volumes/isar_hub/landing/files/reference/ -p "$HUB" >/dev/null
databricks fs cp -r --overwrite "$OUT/landing" dbfs:/Volumes/isar_hub/landing/files/ -p "$HUB" >/dev/null
echo "uploaded"

#!/usr/bin/env bash
# Runs the install scripts of one image on the builder, in the order of
# images/<image>/image.json. The SSM runbook downloads this folder from S3
# and starts this file.
# Use: bash run.sh <image>
set -euo pipefail

image="${1:?Use: run.sh <image>}"
here="$(cd "$(dirname "$0")" && pwd)"

scripts="$(python3 -c 'import json, sys; print("\n".join(json.load(open(sys.argv[1]))["scripts"]))' "$here/$image/image.json")"

while IFS= read -r script; do
  echo "== run $script =="
  bash -euo pipefail "$here/$script"
done <<< "$scripts"

echo "== all scripts done for $image =="

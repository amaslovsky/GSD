#!/usr/bin/env bash
set -euo pipefail

CONTAINER_NAME="finally"

if docker container inspect "$CONTAINER_NAME" >/dev/null 2>&1; then
  echo "Stopping $CONTAINER_NAME..."
  docker rm -f "$CONTAINER_NAME"
  echo "Stopped. Volume 'finally-data' preserved (use 'docker volume rm finally-data' to delete)."
else
  echo "No running $CONTAINER_NAME container."
fi
#!/usr/bin/env bash
set -euo pipefail

IMAGE_NAME="finally"
CONTAINER_NAME="finally"
PORT="${PORT:-8000}"

# Build if image doesn't exist
if ! docker image inspect "$IMAGE_NAME" >/dev/null 2>&1; then
  echo "Building $IMAGE_NAME image..."
  docker build -t "$IMAGE_NAME" .
fi

# Remove any stale container (idempotent)
if docker container inspect "$CONTAINER_NAME" >/dev/null 2>&1; then
  echo "Stopping existing $CONTAINER_NAME container..."
  docker rm -f "$CONTAINER_NAME"
fi

# Ensure .env exists
if [ ! -f .env ]; then
  if [ -f .env.example ]; then
    echo "No .env file found; copying .env.example to .env"
    cp .env.example .env
  else
    echo "WARNING: no .env or .env.example; container will run without env"
  fi
fi

# Run the container
docker run -d \
  --name "$CONTAINER_NAME" \
  -p "$PORT:8000" \
  -v finally-data:/app/db \
  --env-file .env \
  "$IMAGE_NAME"

echo "FinAlly starting at http://localhost:$PORT"
echo "Container: $CONTAINER_NAME (volume: finally-data)"

# Open the browser (macOS only)
if command -v open >/dev/null 2>&1; then
  sleep 1
  open "http://localhost:$PORT" || true
fi
# FinAlly Windows launcher
$ErrorActionPreference = "Stop"

$IMAGE_NAME = "finally"
$CONTAINER_NAME = "finally"
$PORT = if ($env:PORT) { $env:PORT } else { "8000" }

# Build if image doesn't exist
$imageExists = docker image inspect $IMAGE_NAME 2>$null
if (-not $imageExists) {
    Write-Host "Building $IMAGE_NAME image..."
    docker build -t $IMAGE_NAME .
}

# Remove any stale container (idempotent)
$containerExists = docker container inspect $CONTAINER_NAME 2>$null
if ($containerExists) {
    Write-Host "Stopping existing $CONTAINER_NAME container..."
    docker rm -f $CONTAINER_NAME
}

# Ensure .env exists
if (-not (Test-Path .env)) {
    if (Test-Path .env.example) {
        Write-Host "No .env file found; copying .env.example to .env"
        Copy-Item .env.example .env
    } else {
        Write-Host "WARNING: no .env or .env.example; container will run without env"
    }
}

# Run the container
docker run -d `
    --name $CONTAINER_NAME `
    -p "${PORT}:8000" `
    -v finally-data:/app/db `
    --env-file .env `
    $IMAGE_NAME

Write-Host "FinAlly starting at http://localhost:$PORT"
Write-Host "Container: $CONTAINER_NAME (volume: finally-data)"

# Open the browser (Windows only)
$url = "http://localhost:$PORT"
Start-Process $url
# FinAlly Windows stopper
$ErrorActionPreference = "Stop"

$CONTAINER_NAME = "finally"

$containerExists = docker container inspect $CONTAINER_NAME 2>$null
if ($containerExists) {
    Write-Host "Stopping $CONTAINER_NAME..."
    docker rm -f $CONTAINER_NAME
    Write-Host "Stopped. Volume 'finally-data' preserved (use 'docker volume rm finally-data' to delete)."
} else {
    Write-Host "No running $CONTAINER_NAME container."
}
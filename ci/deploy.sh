#!/bin/sh
set -eu

: "${API_IMAGE:?Missing image tag}"
: "${APP_ENV:?Missing Compose environment file}"

compose() {
    docker compose --project-name auto_systems --env-file "$APP_ENV" "$@"
}

expected=$(docker image inspect --format '{{.Id}}' "$API_IMAGE")
current=$(compose ps -q api)
if [ -n "$current" ]; then
    previous=$(docker inspect --format '{{.Image}}' "$current")
fi

check_release() {
    actual=$(docker inspect --format '{{.Image}}' "$(compose ps -q api)") || return 1
    [ "$actual" = "$expected" ] || return 1
    curl --fail --silent --show-error --max-time 10 --write-out ' (HTTP %{http_code})\n' \
        http://host.docker.internal:8000/health
}

if compose up -d --no-build --pull never --wait --wait-timeout 90 api && check_release; then
    docker tag "$API_IMAGE" auto_systems-api:latest
    echo "Deployed $API_IMAGE"
    exit 0
fi

if [ -n "$current" ]; then
    echo "Deployment failed. Restoring the previous API image." >&2
    docker tag "$previous" auto-systems-api:rollback
    export API_IMAGE=auto-systems-api:rollback
    compose up -d --no-build --pull never --wait --wait-timeout 90 api
fi
exit 1

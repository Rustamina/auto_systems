#!/bin/sh
set -eu

: "${API_IMAGE:?Missing image tag}"
: "${APP_ENV:?Missing Compose environment file}"
: "${MONITORING_VOLUME:?Missing monitoring configuration version}"

# The Jenkins workspace is temporary and lives inside the deployment agent.
export MONITORING_SOURCE=monitoring_config
tar --mode='u=rwX,go=rX' -C monitoring -cf monitoring.tar .
docker run --rm -i --user 0:0 --entrypoint tar \
    -v "$MONITORING_VOLUME:/config" "$API_IMAGE" -xf - -C /config < monitoring.tar

compose() {
    docker compose --project-name auto_systems --env-file "$APP_ENV" "$@"
}

expected=$(docker image inspect --format '{{.Id}}' "$API_IMAGE")
compose pull --policy missing prometheus grafana
compose up -d --no-build --pull never --wait --wait-timeout 120 prometheus grafana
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

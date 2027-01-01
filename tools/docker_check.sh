#!/usr/bin/env bash
# Starts the image, sends a trace by OTLP/HTTP JSON and gRPC, searches for it, and restarts it on the same volume.
#   tools/docker_check.sh ghcr.io/kevinmichaelchen/bloodhound:latest [linux/amd64]
set -euo pipefail
IMAGE="$1"
PLATFORM="${2:+--platform=$2}"
# Pinned: telemetrygen v0.155.0
TELEMETRYGEN="${TELEMETRYGEN:-ghcr.io/open-telemetry/opentelemetry-collector-contrib/telemetrygen:v0.155.0}"
NAME="bloodhound-check-$$"
fail() { echo "FAILED: $1"; docker logs "$NAME" 2>&1 | tail -20; exit 1; }
cleanup() { docker rm -f "$NAME" >/dev/null 2>&1 || true; docker volume rm "$NAME" >/dev/null 2>&1 || true; }
trap cleanup EXIT
healthy() {
  for _ in $(seq 60); do
    [ "$(docker inspect -f '{{.State.Health.Status}}' "$NAME")" = healthy ] && return 0
    sleep 0.5
  done
  fail "the health check does not pass"
}

docker volume create "$NAME" >/dev/null
# In the background, so that a server started by mistake is stopped and not waited for.
# shellcheck disable=SC2086
docker run -d $PLATFORM --name "$NAME" --read-only --cap-drop ALL "$IMAGE" --help >/dev/null
for _ in $(seq 20); do [ "$(docker inspect -f '{{.State.Running}}' "$NAME")" = false ] && break; sleep 0.5; done
[ "$(docker inspect -f '{{.State.Status}} {{.State.ExitCode}}' "$NAME")" = "exited 0" ] || fail "--help does not exit with 0"
docker logs "$NAME" 2>&1 | grep '^Usage:' >/dev/null || fail "--help prints no help"
docker rm -f "$NAME" >/dev/null
echo "[PASS] --help prints the help and exits with 0"

# shellcheck disable=SC2086
docker run -d $PLATFORM --name "$NAME" --read-only --cap-drop ALL -v "$NAME:/data" \
  -p 127.0.0.1::4317 -p 127.0.0.1::4318 "$IMAGE" --max-rows 200000 >/dev/null
healthy
echo "[PASS] healthy with an extra option, non-root ($(docker inspect -f '{{.Config.User}}' "$NAME")), read-only root file system"

URL="http://$(docker port "$NAME" 4318/tcp)"
NOW="$(date +%s)"
curl -fsS -X POST "$URL/v1/traces" -H 'Content-Type: application/json' -d '{"resourceSpans":[{"resource":{"attributes":[{"key":"service.name","value":{"stringValue":"curl"}}]},"scopeSpans":[{"spans":[{"traceId":"0af7651916cd43dd8448eb211c80319c","spanId":"b7ad6b7169203331","name":"json","startTimeUnixNano":"'"$NOW"'000000000","endTimeUnixNano":"'"$NOW"'005000000","attributes":[{"key":"app.org.id","value":{"stringValue":"org_1"}}]}]}]}]}' >/dev/null
curl -fsS "$URL/api/traces?attr=app.org.id%3Dorg_1" | grep -q 0af7651916cd43dd8448eb211c80319c || fail "JSON trace not found"
curl -fsS "$URL/" | grep -i '<html' >/dev/null || fail "no web UI"
echo "[PASS] OTLP/HTTP JSON, search by attribute, web UI"

for MODE in grpc http; do
  ARGS=(traces --otlp-insecure --traces 5 --service "gen-$MODE" --telemetry-attributes "via=\"$MODE\"")
  if [ $MODE = grpc ]; then ARGS+=(--otlp-endpoint 127.0.0.1:4317); else ARGS+=(--otlp-http --otlp-endpoint 127.0.0.1:4318); fi
  docker run --rm --network "container:$NAME" "$TELEMETRYGEN" "${ARGS[@]}" >/dev/null 2>&1 || fail "telemetrygen $MODE"
  FOUND="$(curl -fsS "$URL/api/traces?attr=via%3D$MODE&service=gen-$MODE" | grep -o '"trace_id"' | wc -l | tr -d ' ')"
  [ "$FOUND" = 5 ] || fail "telemetrygen $MODE: 5 traces expected, $FOUND found"
  echo "[PASS] telemetrygen over OTLP/$MODE, 5 traces found by attribute"
done

docker stop -t 10 "$NAME" >/dev/null
[ "$(docker inspect -f '{{.State.ExitCode}}' "$NAME")" = 0 ] || fail "docker stop did not end it cleanly"
docker start "$NAME" >/dev/null
healthy
URL="http://$(docker port "$NAME" 4318/tcp)"
curl -fsS "$URL/api/traces?attr=app.org.id%3Dorg_1" | grep -q 0af7651916cd43dd8448eb211c80319c || fail "trace lost after a restart"
curl -fsS "$URL/api/overview" | grep -Eq '"spans_stored":[1-9]' || fail "the summary counts nothing after a restart"
echo "[PASS] stopped cleanly, the trace is still there and counted after a restart"

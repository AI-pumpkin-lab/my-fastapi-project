#!/usr/bin/env bash
# From the project root: bash /path/to/fastapi-mac-check.sh
# On a different Docker context: DOCKER_TEST_CONTEXT=default bash /path/to/fastapi-mac-check.sh
set -euo pipefail

docker_context=${DOCKER_TEST_CONTEXT:-desktop-linux}
run_id="fastapi-check-$(date +%s)-$$"
todo_container="$run_id-todo"
short_container="$run_id-shorturl"
todo_volume="${run_id}_todo_data"
short_volume="${run_id}_shorturl_data"
todo_base=http://127.0.0.1:8000
short_base=http://127.0.0.1:8001
todo_image=todo-service:latest
short_image=shorturl-service:latest
destination=https://example.com/articles/fastapi

docker_local() {
  env -u DOCKER_HOST -u DOCKER_CONTEXT docker --context "$docker_context" "$@"
}

cleanup() {
  local exit_code=$?
  if [ "$exit_code" -ne 0 ]; then
    docker_local logs --tail 25 "$todo_container" >&2 || true
    docker_local logs --tail 25 "$short_container" >&2 || true
  fi
  docker_local rm -f "$todo_container" "$short_container" >/dev/null 2>&1 || true
  docker_local volume rm "$todo_volume" "$short_volume" >/dev/null 2>&1 || true
}

start_services() {
  docker_local run -d --name "$todo_container" -p 127.0.0.1:8000:80 \
    -v "$todo_volume:/app/data" "$todo_image" >/dev/null
  docker_local run -d --name "$short_container" -p 127.0.0.1:8001:80 \
    -v "$short_volume:/app/data" "$short_image" >/dev/null
  for base in "$todo_base" "$short_base"; do
    curl -fsS --max-time 2 --retry 20 --retry-delay 1 --retry-connrefused \
      "$base/docs" >/dev/null
  done
}

json_field() {
  python3 -c 'import json, sys; print(json.load(sys.stdin)[sys.argv[1]])' "$1"
}

http_status() {
  curl -sS -o /dev/null -w '%{http_code}' "$@"
}

test -f todo_app/Dockerfile && test -f shorturl_app/Dockerfile || {
  echo 'Run this script from the project root.' >&2
  exit 1
}
docker_local info --format 'Docker Engine {{.ServerVersion}}'
docker_local build -t "$todo_image" todo_app/
docker_local build -t "$short_image" shorturl_app/
trap cleanup EXIT
docker_local volume create "$todo_volume"
docker_local volume create "$short_volume"
start_services
echo 'PASS: both /docs endpoints are available'

task=$(curl -fsS "$todo_base/items" -H 'Content-Type: application/json' \
  -d '{"title":"Docker volume check"}')
task_id=$(json_field id <<< "$task")
test "$(json_field completed <<< "$task")" = False
test "$(curl -fsS "$todo_base/items/$task_id" | json_field title)" = 'Docker volume check'
updated=$(curl -fsS -X PUT "$todo_base/items/$task_id" -H 'Content-Type: application/json' \
  -d '{"title":"Docker volume check","completed":true}')
test "$(json_field completed <<< "$updated")" = True

link=$(curl -fsS "$short_base/shorten" -H 'Content-Type: application/json' \
  -d '{"url":"https://example.com/articles/fastapi"}')
short_id=$(json_field short_id <<< "$link")
test "$(json_field short_url <<< "$link")" = "$short_base/$short_id"
redirect=$(curl -sS -o /dev/null -w '%{http_code} %{redirect_url}' "$short_base/$short_id")
test "$redirect" = "307 $destination"
test "$(curl -fsS "$short_base/stats/$short_id" | json_field full_url)" = "$destination"
echo 'PASS: task creation, retrieval, update, URL shortening, redirect and stats'

docker_local rm -f "$todo_container" "$short_container" >/dev/null
start_services
curl -fsS "$todo_base/items" | python3 -c '
import json, sys
tasks = json.load(sys.stdin)
assert any(task["id"] == int(sys.argv[1]) and task["completed"] for task in tasks)
' "$task_id"
test "$(curl -fsS "$short_base/stats/$short_id" | json_field full_url)" = "$destination"
test "$(http_status "$short_base/missing-id")" = 404
test "$(http_status -X DELETE "$todo_base/items/$task_id")" = 204
test "$(http_status "$todo_base/items/$task_id")" = 404
echo 'PASS: both records survived container recreation with the same volumes'
echo 'PASS: task deletion and 404 for missing records'
echo "Images available locally: $todo_image and $short_image"


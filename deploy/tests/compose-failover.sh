#!/usr/bin/env bash
# Stops parts of the Docker Compose setup and checks that the app keeps working.
set -euo pipefail

site=http://localhost:8000
work=$(mktemp -d)

step() { printf '\n== %s\n' "$*"; }
fail() { echo "FAILED: $*"; exit 1; }
first_container() { docker compose ps --quiet "$1" | head -1; }

# Send requests for some seconds and write the number that failed to a file.
send_requests() {
  local ends=$((SECONDS + $1)) sent=0 failed=0
  while ((SECONDS < ends)); do
    sent=$((sent + 1))
    curl --silent --fail --max-time 12 --output /dev/null "$site/health/ready" || failed=$((failed + 1))
    sleep 0.05
  done
  echo "$sent requests, $failed failed"
  echo "$failed" > "$work/failed"
}

wait_for_alert() {
  for _ in $(seq 40); do
    curl --silent "http://localhost:9093/api/v2/alerts?active=true" | grep --quiet "\"$1\"" && return
    sleep 5
  done
  fail "the alert $1 did not fire"
}

step "Two copies of the API and the worker are running"
[ "$(docker compose ps --quiet api | wc -l)" = 2 ] || fail "expected 2 API copies"
[ "$(docker compose ps --quiet worker | wc -l)" = 2 ] || fail "expected 2 workers"
curl --silent --fail "$site/health/ready"

step "An API copy dies while requests arrive"
send_requests 15 &
sleep 4
docker kill "$(first_container api)" > /dev/null
wait $!
[ "$(cat "$work/failed")" = 0 ] || fail "users saw errors"

step "A worker dies"
docker kill "$(first_container worker)" > /dev/null
sleep 35
curl --silent --fail "$site/health/ready" | tee "$work/ready"
grep --quiet '"worker":true' "$work/ready" || fail "the second worker does not run"

step "The cache dies"
docker kill "$(first_container cache)" > /dev/null
curl --silent --fail "$site/health/ready" | tee "$work/ready"
grep --quiet '"cache":false' "$work/ready" || fail "the cache should be down"
curl --silent --fail --output /dev/null "$site/" || fail "the dashboard needs the cache"
code=$(curl --silent --output "$work/body" --write-out '%{http_code}' --json '{"topic": "test"}' "$site/api/research-runs")
[ "$code" = 409 ] || fail "starting a run needs the cache: HTTP $code $(cat "$work/body")"

step "The alerts fire and appear on the Status page"
for alert in ApiCopyMissing WorkerCopyMissing DependencyDown; do
  wait_for_alert "$alert"
  echo "$alert"
done
curl --silent --fail "$site/status" | grep --only-matching "Only one API copy is running" || fail "the page shows no alert"

step "Everything comes back"
docker compose up --detach --wait api worker cache load-balancer
curl --silent --fail "$site/health/ready"

printf '\nAll Docker Compose failover checks passed.\n'

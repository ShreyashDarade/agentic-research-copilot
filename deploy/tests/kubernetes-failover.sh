#!/usr/bin/env bash
# Kills every part of the Kubernetes setup in turn and checks that the app and its data survive.
# Expects the cluster and the images that the CI workflow prepares.
set -euo pipefail

here=$(cd "$(dirname "$0")" && pwd)
cluster=${CLUSTER_NAME:?}
password=test-only-password
work=$(mktemp -d)

step() { printf '\n== %s\n' "$*"; }
fail() {
  echo "FAILED: $*"
  kubectl get pods --output wide
  kubectl get events --sort-by=.lastTimestamp | tail -40
  exit 1
}
request() { kubectl exec probe -- curl --silent --show-error --fail --max-time 10 --user "test:$password" "$@"; }
primary() { kubectl get cluster postgres --output jsonpath='{.status.currentPrimary}'; }
query() { kubectl exec "$(primary)" --container postgres -- psql --dbname research --tuples-only --no-align --command "$1"; }

# Send requests for some seconds, as a load balancer that retries once would.
send_requests() {
  kubectl exec probe -- sh -c "
    ends=\$((\$(date +%s) + $1)); sent=0; failed=0
    while [ \$(date +%s) -lt \$ends ]; do
      sent=\$((sent + 1))
      curl -sf --max-time 5 --retry 1 --retry-delay 0 --retry-all-errors -o /dev/null http://app-api/health/ready || failed=\$((failed + 1))
      sleep 0.05
    done
    echo \"\$sent requests, \$failed failed\"; [ \$failed = 0 ]"
}

# Repeat a command until it works, and print how long that took.
wait_until() {
  local what=$1 limit=$2 started=$SECONDS
  shift 2
  until "$@" > "$work/out" 2>&1; do
    ((SECONDS - started < limit)) || { cat "$work/out"; fail "$what took longer than $limit s"; }
    sleep 1
  done
  echo "$what: ready after $((SECONDS - started)) s"
}
can_save() { printf 'kept' | kubectl exec --stdin probe -- curl --silent --fail --max-time 5 --user "test:$password" --form 'file=@-;filename=kept.txt' http://app-api/api/files; }
worker_finished_job_since() { [ "$(query "SELECT count(*) FROM procrastinate_events WHERE type = 'succeeded' AND at > '$1'")" -gt 0 ]; }
passages() { request --json '{"exact": true}' http://qdrant:6333/collections/research_evidence/points/count | grep --quiet '"count":60'; }

step "Install PostgreSQL, Qdrant and the app"
kubectl apply --server-side --filename "https://raw.githubusercontent.com/cloudnative-pg/cloudnative-pg/release-1.31/releases/cnpg-1.31.0.yaml" > /dev/null
kubectl wait --for=condition=Available deployment --all --namespace cnpg-system --timeout 180s
for kind in prometheusrules podmonitors; do
  kubectl apply --server-side --filename "https://raw.githubusercontent.com/prometheus-operator/prometheus-operator/v0.83.0/example/prometheus-operator-crd/monitoring.coreos.com_$kind.yaml" > /dev/null
done
wait_until "PostgreSQL operator" 120 kubectl apply --filename "$here/../kubernetes/postgres.yaml"
kubectl apply --filename "$here/../kubernetes/backup-volume.yaml"
helm repo add qdrant https://qdrant.github.io/qdrant-helm > /dev/null
helm upgrade --install qdrant qdrant/qdrant --version 1.15.5 --values "$here/../kubernetes/qdrant-values.yaml" > /dev/null
kubectl run probe --image curlimages/curl:8.17.0 --overrides "{\"spec\": {\"nodeName\": \"$cluster-control-plane\"}}" --command -- sleep infinity
kubectl wait --for=condition=Ready cluster/postgres --timeout 420s
kubectl rollout status statefulset/qdrant --timeout 240s
kubectl create secret generic research-copilot \
  --from-literal=ENCRYPTION_KEY="$(head -c 32 /dev/urandom | base64 | tr '+/' '-_')" \
  --from-literal=AUTH_USERNAME=test --from-literal=AUTH_PASSWORD="$password"
install_app() {
  helm upgrade --install app "$here/../helm/research-copilot" --rollback-on-failure --wait --timeout "$1" \
    --set image.repository=research-copilot --set migrationImage.repository=research-copilot-migrations \
    --set migrationImage.tag=test --set monitoring.enabled=true "${@:2}"
}
install_app 6m --set image.tag=test > /dev/null || fail "the installation failed"
kubectl wait --for=condition=Ready pod/probe --timeout 60s
request http://app-api/health/ready
echo
kubectl get pods --output custom-columns=POD:.metadata.name,NODE:.spec.nodeName

step "Save data to look for later"
can_save
python3 -c "
import json, random
print(json.dumps({'points': [{'id': n, 'vector': [random.random() for _ in range(384)]} for n in range(1, 61)]}))" > "$work/points"
kubectl exec --stdin probe -- curl --silent --fail --request PUT --json @- "http://qdrant:6333/collections/research_evidence/points?wait=true" < "$work/points"
passages || fail "the passages were not saved"

step "An API copy crashes while requests arrive"
send_requests 15 &
sleep 4
kubectl delete pod --force --grace-period 0 "$(kubectl get pods --selector app.kubernetes.io/component=api --output name | head -1 | cut -d/ -f2)" 2> /dev/null
wait $! || fail "users saw errors"
kubectl rollout status deployment/app-api --timeout 120s

step "A Qdrant node crashes"
kubectl delete pod qdrant-1 --force --grace-period 0 2> /dev/null
wait_until "All 60 passages" 60 passages

step "The cache crashes"
kubectl delete pod --selector app.kubernetes.io/component=cache --force --grace-period 0 2> /dev/null
wait_until "Saving a file" 20 can_save

step "The machine with the main PostgreSQL copy dies"
old_primary=$(primary)
machine=$(kubectl get pod "$old_primary" --output jsonpath='{.spec.nodeName}')
saved=$(query "SELECT string_agg(id, ',') FROM uploaded_files")
died_at=$(date --utc +%FT%TZ)
docker stop "$machine" > /dev/null
echo "Stopped $machine with $old_primary"
wait_until "Saving a file after failover" 240 can_save
[ "$(primary)" != "$old_primary" ] || fail "no standby took over"
lost=$(query "SELECT count(*) FROM unnest(string_to_array('$saved', ',')) AS file(id) WHERE id NOT IN (SELECT id FROM uploaded_files)")
[ "$lost" = 0 ] || fail "$lost of these files were lost: $saved"
echo "$(primary) took over and still has every file: $saved"
wait_until "Searching passages" 60 passages
wait_until "A worker finishing a job" 240 worker_finished_job_since "$died_at"
docker start "$machine" > /dev/null
kubectl wait --for=condition=Ready "node/$machine" --timeout 120s

step "A broken release rolls itself back"
if install_app 90s --set image.tag=does-not-exist > "$work/out" 2>&1; then fail "the broken release was accepted"; fi
grep --ignore-case --max-count 1 "roll" "$work/out" || true
request http://app-api/health/live
image=$(kubectl get deployment app-api --output jsonpath='{.spec.template.spec.containers[0].image}')
[ "$image" = research-copilot:test ] || fail "the old version is not back: $image"
echo " still on $image"

step "A backup can be made and read"
kubectl create job --from=cronjob/app-backup backup-now
kubectl wait --for=condition=Complete job/backup-now --timeout 120s || fail "the backup failed"
kubectl logs job/backup-now

printf '\nAll Kubernetes failover checks passed.\n'

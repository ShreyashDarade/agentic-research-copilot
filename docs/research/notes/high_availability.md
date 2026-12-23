# High availability research (checked 2026-12-23)

Nothing here has been run. "UNCONFIRMED" = not verified against an official page or source in this session.

## Version pins

| Component | Pin |
|---|---|
| CloudNativePG operator | 1.31.0 (K8s 1.35-1.37; PG 15-19) |
| PostgreSQL operand | `ghcr.io/cloudnative-pg/postgresql:18.7-202612210809-minimal-trixie` |
| Qdrant chart / image | `qdrant/qdrant` chart 1.15.5 (appVersion v1.15.5) |
| Caddy | `caddy:2.11.9-alpine` (tag family confirmed; exact `-alpine` tag UNCONFIRMED) |
| Prometheus | `prom/prometheus:v3.17.0` (LTS line: v3.13.7) |
| Alertmanager | `prom/alertmanager:v0.35.1` |
| Redis / Valkey | `redis:8.12.2-alpine` / `valkey/valkey:9.2.2-alpine3.25` |
| Helm | v4.3.3 (v3.22.2 is the Helm 3 line) |
| kind / kind-action | v0.33.0 / `helm/kind-action@v1.15.2` |
| cashews / slowapi / limits / uvicorn | 7.6.0 / 0.1.10 / 5.8.0 / 0.58.0 |

## 1. CloudNativePG

```bash
kubectl apply --server-side -f https://raw.githubusercontent.com/cloudnative-pg/cloudnative-pg/release-1.31/releases/cnpg-1.31.0.yaml   # URL returns 200
kubectl rollout status deploy/cnpg-controller-manager -n cnpg-system   # deployment name UNCONFIRMED (standard)
```

```yaml
apiVersion: postgresql.cnpg.io/v1
kind: Cluster
metadata:
  name: pg
spec:
  instances: 3
  imageName: ghcr.io/cloudnative-pg/postgresql:18.7-202612210809-minimal-trixie
  storage: {size: 1Gi}
  bootstrap:
    initdb: {database: app, owner: app}
  postgresql:
    synchronous:
      method: any
      number: 1
      dataDurability: required   # default; "preferred" trades RPO=0 for write availability
      failoverQuorum: true
```

- Services: `pg-rw` (primary), `pg-ro` (standbys), `pg-r` (any). Secret `pg-app` (basic-auth): `username`, `password`, hostname, port, dbname, `.pgpass`, `uri`, `jdbc-uri`, `fqdn-uri`, `fqdn-jdbc-uri`. `pg-superuser` exists only with `enableSuperuserAccess: true`.
- 1.31 change: `CONNECT` is revoked from `PUBLIC` on operator-created databases. Extra roles (e.g. a separate migration or worker role) need an explicit `GRANT CONNECT`. Using the `app` owner avoids this.
- Failover timing: `failoverDelay` default 0; primary lease `leaseDurationSeconds` 15, renew 10, retry 2. Node loss: Kubernetes marks the pod unready after about 40-55 s (`node-monitor-grace-period` 50 s on 1.32+), then failover starts. Pod/process crash is much faster; the "seconds, under 30 s" figure is UNCONFIRMED, so give CI a generous deadline (180 s).
- `required` + 3 instances + `number: 1`: one loss is fine; losing both standbys blocks writes.
- Clients: connect only to `pg-rw`; existing TCP sessions die on failover. Use a psycopg pool with `check=AsyncConnectionPool.check_connection`, `max_lifetime`, `reconnect_timeout`, libpq `connect_timeout=5&keepalives=1&keepalives_idle=10&keepalives_interval=5&keepalives_count=3`. Retry only idempotent transactions; a commit whose reply was lost may have succeeded.
- LISTEN/NOTIFY does not survive failover; Procrastinate's polling is the backstop (reconnect behaviour of its listener UNCONFIRMED; verify in the chaos test, and have the worker exit and restart on fatal DB errors).
- Liquibase Job: target `pg-rw`, wait for the Cluster to be Ready first (`kubectl wait --for=condition=Ready cluster/pg`). A failover can leave `DATABASECHANGELOGLOCK` held (`liquibase release-locks`).

### Procrastinate stalled jobs (required for worker redundancy)
A killed worker leaves jobs in `doing` forever. Heartbeat every 10 s, stalled after 30 s. Add:

```python
@app.periodic(cron="* * * * *")   # docs use */10
@app.task(queueing_lock="retry_stalled_jobs", pass_context=True)
async def retry_stalled_jobs(context, timestamp):
    for job in await app.job_manager.get_stalled_jobs():
        await app.job_manager.retry_job(job)
```
Jobs can run twice, so tasks must be idempotent. Give the container `stop_grace_period` / `terminationGracePeriodSeconds` longer than a normal job.

## 2. Qdrant distributed

```yaml
# values.yaml  (helm repo add qdrant https://qdrant.github.io/qdrant-helm)
replicaCount: 3
image: {tag: v1.15.5}
config:
  cluster: {enabled: true}
  storage:
    collection:
      replication_factor: 2
      write_consistency_factor: 1
podDisruptionBudget: {enabled: true, maxUnavailable: 1}
topologySpreadConstraints:
  - maxSkew: 1
    topologyKey: kubernetes.io/hostname
    whenUnsatisfiable: DoNotSchedule
    labelSelector: {matchLabels: {app.kubernetes.io/name: qdrant}}
```
`helm upgrade --install qdrant qdrant/qdrant --version 1.15.5 -f values.yaml`

- 3 nodes minimum: Raft needs a majority (2 nodes cannot lose one). Standard Raft; the Qdrant page fetched gives no number.
- `replication_factor: 2`, `write_consistency_factor: 1`, `shard_number: 6` (guidance: at least 2 shards per node, multiple of node count; default is node count; immutable without recreating).
- RF=3 / WCF=2 is the stricter option (majority writes, 3x storage).
- Config defaults apply only to newly created collections. Also pass the three values in `create_collection` (the app creates the collection, possibly via `langchain-qdrant` `collection_create_options`). An existing RF=1 collection needs `update_collection(replication_factor=2)` plus shard replication; raising the number alone does not create replicas on self-hosted (UNCONFIRMED for 1.15.5; simplest is recreate).
- Chart already sets `cluster.enabled: true`, bootstraps from pod 0 via the headless service, and uses `podManagementPolicy: Parallel` (keep it). Liveness and startup probes are off by default; readiness is on.
- A StatefulSet pod on a dead node is not recreated elsewhere until the node returns or is deleted. Redundancy comes from replicas, not rescheduling.
- Client: connect to the ClusterIP service `qdrant:6333`; retry on connection errors. Compose target keeps a single Qdrant node (a 1-machine cluster adds no host redundancy), so it remains a SPOF there; same for Postgres and Redis unless replicated.
- The repo lock has `qdrant-client` 1.15.1, server 1.15.5: compatible.

## 3. Caddy in Compose

```caddyfile
:80 {
    reverse_proxy {
        dynamic a api 8000 {
            refresh 2s
        }
        lb_policy round_robin
        lb_try_duration 10s
        lb_try_interval 250ms
        fail_duration 10s
        max_fails 1
        transport http {
            dial_timeout 2s
        }
    }
}
```
- Active health checks (`health_uri`) do NOT run with dynamic upstreams. Only passive checks. Add `unhealthy_status 503` if readiness should eject a replica (no readiness gating otherwise).
- Only GET is retried after a connection was established; dial failures are retried for any method. Do not widen `lb_retry_match` to POST without idempotency keys.
- DNS `refresh` default is 1m; set it low.
- SSE/streaming: `text/event-stream` is flushed automatically; `flush_interval -1` if needed (UNCONFIRMED this session).
- HTTPS: replace `:80` with a real domain for automatic certificates (needs ports 80/443 and public DNS; persist the `/data` volume). `localhost { }` uses Caddy's internal CA (UNCONFIRMED this session; standard behaviour).
- X-Forwarded-For: Caddy discards client-supplied `X-Forwarded-*` unless `trusted_proxies` is set. Do not set it when Caddy is the edge.
- Uvicorn: `proxy_headers` is on by default but trusts only 127.0.0.1. Set `FORWARDED_ALLOW_IPS` (or `--forwarded-allow-ips` / `uvicorn.run(forwarded_allow_ips=...)`) to the Compose network CIDR (give the network a fixed `ipam` subnet). `*` is safe only if the API port is not published. Without this, every client shares Caddy's IP and one rate-limit bucket. `app/main.py` calls `uvicorn.run`, so pass it there or use the env var.
- Replicas: `deploy: {replicas: 2}`, no `container_name`, no host `ports` on api.
- Compose restarts containers on exit, not on "unhealthy" status.

## 4. Cache and rate limiting

| Library | Latest | State | Python 3.14 |
|---|---|---|---|
| cashews | 7.6.0 (2026-09) | active | classifier yes |
| aiocache | 0.12.3 (2024-09) | no release in 2 years | classifiers stop at 3.11 |
| fastapi-cache2 | 0.2.2 (2024-07) | stale | classifiers stop at 3.12 |

Decision: **cashews**. Connection errors are suppressed by default (`suppress=True`), so a down Redis means cache miss.

```python
from cashews import cache
cache.setup(settings.redis_url, secret=settings.cache_secret,   # signs pickled values
            socket_connect_timeout=0.2, socket_timeout=0.2)

@cache(ttl="5m", key="search:{query}")
async def search(query: str): ...
```
Without short timeouts a blackholed Redis stalls every request. Do not rely on `@cache.locked` for correctness when errors are suppressed.

slowapi:
```python
limiter = Limiter(
    key_func=get_remote_address,
    storage_uri=settings.redis_url or "memory://",
    storage_options={"socket_connect_timeout": 0.2, "socket_timeout": 0.2},
    in_memory_fallback_enabled=True,   # or in_memory_fallback=["60/minute"]
    swallow_errors=True,
    key_prefix="rl",
)
```
- On storage error: falls back to in-memory (per replica, so effective limit is multiplied by replica count); rechecks with exponential backoff.
- slowapi uses the synchronous redis client, so calls block the event loop: keep timeouts short.
- Dependencies: add `redis>=7,<8`. `limits[redis]` requires `redis<8` and `slowapi[redis]` requires `redis<4`, so do not use the slowapi extra. redis-py latest is 8.2.1.
- slowapi 0.1.10 has no 3.14 classifier and calls `asyncio.iscoroutinefunction` (deprecated in 3.14, warning only).
- Redis-down must not fail `/ready`, or fail-open is pointless.

## 5. Prometheus and Alertmanager

```yaml
# prometheus.yml
rule_files: [/etc/prometheus/rules.yml]
alerting:
  alertmanagers:
    - static_configs: [{targets: ["alertmanager:9093"]}]
scrape_configs:
  - job_name: api
    dns_sd_configs:
      - {names: [api], type: A, port: 8000, refresh_interval: 10s}
```
`type` defaults to SRV, so `type: A` and `port` are mandatory.

```yaml
# rules.yml
groups:
  - name: availability
    rules:
      - alert: ApiReplicaDown
        expr: up{job="api"} == 0
        for: 30s
        labels: {severity: warning}
        annotations: {summary: "{{ $labels.instance }} down"}
      - alert: ApiAllDown
        expr: absent(up{job="api"} == 1)
        for: 30s
        labels: {severity: critical}
```
A removed container disappears from DNS, so `up == 0` never fires for it. Also alert on `count(up{job="api"} == 1) < 2`. The worker needs its own `/metrics` port and scrape job.

Check: `docker run --rm --entrypoint promtool -v ./ops:/c prom/prometheus:v3.17.0 check rules /c/rules.yml` (`check config` for prometheus.yml; `amtool check-config` in the alertmanager image).

```yaml
# alertmanager.yml
route: {receiver: default, group_wait: 10s}
receivers:
  - name: default
    # enable exactly one, file mounted as a Docker secret:
    # slack_configs:   [{api_url_file: /run/secrets/slack_webhook, channel: "#alerts"}]
    # discord_configs: [{webhook_url_file: /run/secrets/discord_webhook}]
```
A receiver with no integrations is valid, so the default stack starts without a secret. The secret file must be readable by the container user (nobody).

API: `GET http://alertmanager:9093/api/v2/alerts?active=true&silenced=false&inhibited=false`, optional `filter=alertname="X"` (repeatable). All four flags default true. Response is a list with `labels`, `annotations`, `startsAt`, `status.state`.

## 6. Helm, kind, Deployments

- Helm 4: `--rollback-on-failure` (`--atomic` still parses, deprecated; confirmed in v4.3.3 source). `--wait` takes `watcher|hookOnly|legacy`; default without the flag is `hookOnly`. Use `helm upgrade --install x ./chart --rollback-on-failure --wait --wait-for-jobs --timeout 10m`. Helm 3 gets security fixes only until Feb 2027.
- kind v0.33.0 node images: `kindest/node:v1.36.4@sha256:099e049362a1526b2db71494e1947aae99bd16290d7c895f2b7ea312e3cbfaed` (or v1.37.0 `@sha256:a1ed56cfb0e7b93589bdf97c8cd566405a265939e3620fc4f5de89adff580ae5`).

```yaml
# kind.yaml
kind: Cluster
apiVersion: kind.x-k8s.io/v1alpha4
nodes: [{role: control-plane}, {role: worker}, {role: worker}, {role: worker}]
```
```yaml
- uses: helm/kind-action@v1.15.2
  with: {version: v0.33.0, config: kind.yaml, node_image: "kindest/node:v1.36.4@sha256:099e...", cluster_name: ha}
```
Build images and `kind load docker-image ... --name ha`. A 4-node cluster with PG x3 and Qdrant x3 on a standard GitHub runner is memory-tight: set small requests (runner capacity UNCONFIRMED).

Deployment:
```yaml
replicas: 2
strategy: {type: RollingUpdate, rollingUpdate: {maxUnavailable: 0, maxSurge: 1}}
template:
  spec:
    terminationGracePeriodSeconds: 45
    topologySpreadConstraints:
      - {maxSkew: 1, topologyKey: kubernetes.io/hostname, whenUnsatisfiable: ScheduleAnyway, labelSelector: {matchLabels: {app: api}}}
    tolerations:   # default eviction from a dead node is 300s
      - {key: node.kubernetes.io/unreachable, operator: Exists, effect: NoExecute, tolerationSeconds: 20}
      - {key: node.kubernetes.io/not-ready, operator: Exists, effect: NoExecute, tolerationSeconds: 20}
    containers:
      - name: api
        startupProbe: {httpGet: {path: /health, port: 8000}, periodSeconds: 2, failureThreshold: 60}
        livenessProbe: {httpGet: {path: /health, port: 8000}, periodSeconds: 10}
        readinessProbe: {httpGet: {path: /ready, port: 8000}, periodSeconds: 5, failureThreshold: 2}
        lifecycle: {preStop: {sleep: {seconds: 5}}}
---
apiVersion: policy/v1
kind: PodDisruptionBudget
spec: {maxUnavailable: 1, selector: {matchLabels: {app: api}}}
```
- Paths are placeholders; use the app's real ones. Liveness must not check dependencies.
- PDBs cover voluntary evictions only, not node crashes.
- Spread constraints apply only at scheduling; pods are not rebalanced after a node returns.
- Migrations: a Helm `pre-upgrade` hook cannot run before the database exists on first install. Use a normal Job plus init-container wait, or install the CNPG Cluster separately first. Schema changes must be backward compatible with the previous app version.
- Chaos in kind: `kubectl delete pod --grace-period=0 --force` (crash), `docker stop ha-worker2` (node loss). kind's local-path volumes are node-pinned.

## 7. Redis vs Valkey

- Redis 8+: tri-licence, your choice of RSALv2, SSPLv1 or AGPLv3 (7.2 and earlier BSD-3). Latest 8.12.2.
- Valkey: BSD-3-Clause. Latest 9.2.2.
- Decision: **Valkey** (`valkey/valkey:9.2.2-alpine3.25`): permissive licence, same protocol and `redis://` URL, works with redis-py. Binaries are `valkey-server` / `valkey-cli` (healthcheck `valkey-cli ping`).
- One cache instance is enough because the app fails open; do not add Sentinel.

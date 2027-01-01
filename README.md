# bloodhound

> **This is a modified fork of Matt Croydon's bloodhound** (version 0.1.7), not the original project. It adds trace search by attribute, span links, a container image and Linux arm64 binaries, see [What this fork adds](#what-this-fork-adds). Please don't take problems with this fork to the original project.

**Pure-Blood observability, distributed tracing, HDR latency percentiles, metrics, logs & alerting** (`Blood 0.0.28`, `0 unsafe`, `0` lint findings, MIT licensed) — a small, powerful Datadog-in-a-box built for [Bloodstack](https://bloodstack.org).

Replaces Prometheus + Grafana + Tempo + Loki + Alertmanager with a **single native binary** backed by pure-Blood SQLite 3 (`bsqlite`), statically-linked **AWS-LC TLS 1.3 & Ed25519 Peer mTLS**, multiplexed **HTTP/2 (`h2`/`h2c`)**, **`b4` (`4+2` RS) cold snapshot archiving**, an embedded **`blood-web` dashboard**, and a live **`--top` TUI**.

*(Note: `bloodhound` is a Bloodstack observability server — unrelated to SpecterOps's Active Directory security tool.)*

Docs: <https://kevinmichaelchen.github.io/bloodhound/> (source in `site/`, built with [Bloody](https://bloodydocs.com))

## Run it

```sh
docker run -d --name bloodhound -p 127.0.0.1:4317:4317 -p 127.0.0.1:4318:4318 \
  -v bloodhound-data:/data ghcr.io/kevinmichaelchen/bloodhound:0.1.7-fork.2
```

Send OTLP/gRPC to `:4317` or OTLP/HTTP (JSON or protobuf) to `:4318`, and open <http://127.0.0.1:4318/>. With Compose:

```yaml
services:
  bloodhound:
    image: ghcr.io/kevinmichaelchen/bloodhound:0.1.7-fork.2
    ports:
      - "127.0.0.1:4317:4317" # OTLP/gRPC
      - "127.0.0.1:4318:4318" # OTLP/HTTP, API and web UI
    volumes:
      - bloodhound-data:/data
    # command: ["--max-rows", "200000"] # added to the image's own options
volumes:
  bloodhound-data:
```

- The image runs as user 65532 without a shell and has a health check (`bloodhound query health`). A bind mount for `/data` must be writable for that user.
- Inside the container it listens on all addresses, with no login. Publish the ports on `127.0.0.1` as above, or read about `--ingest-token`, `--readonly-ui` and `--redact` below before you open them to others.
- Binaries for macOS arm64, Linux x86_64 and Linux arm64 with SHA-256 checksums are on the releases page. The Linux ones need glibc 2.38 or newer (Ubuntu 24.04, Debian 13).

## What this fork adds

### Search traces by attribute

In the Traces tab, over HTTP and on the command line. Every condition is an exact `key=value` match on a span attribute or a resource attribute, and all of them can be combined with service, time range and errors only.

```sh
curl 'http://127.0.0.1:4318/api/traces?attr=app.org.id%3Dorg_1&attr=http.route%3D%2Fv1%2Forders&service=web&status=error&since=1700000000000&until=1700003600000&limit=50'
bloodhound query traces --attr app.org.id=org_1 --service web --errors --since 15m
bloodhound query trace 0af7651916cd43dd8448eb211c80319c
```

```json
{"traces":[{"trace_id":"0af7651916cd43dd8448eb211c80319c","service":"web","name":"web.call","spans":2,"errors":1,"duration_us":6000,"status_code":2,"ts_ms":1700000000000}]}
```

| Parameter | Meaning |
|---|---|
| `attr` | `key=value`, URL-encoded, up to 16 times. Numbers and booleans are written as in JSON (`200`, `true`). |
| `service` | a service that takes part in the trace |
| `status=error` | traces with a failed span |
| `since`, `until` | start of the trace, Unix milliseconds |
| `limit` | default 50, at most 200 |

A trace matches when, for each condition, at least one of its spans meets it. Different spans may meet different conditions. A wrong parameter gets a 400. Limits: a key that contains `=` cannot be searched, arrays and maps have no searchable value, and the first 256 attributes of a span or resource are indexed.

### Span links

Links are stored from JSON, protobuf and gRPC, returned as `links` in `GET /api/traces/<id>`, and can be clicked in the span inspector. The resource attributes of each span are returned as `resource`. `/#trace=<id>` in the web UI opens a trace directly.

### Retention

The default cap is now 1,000,000 rows per table (`--max-rows`, was 50,000) next to the unchanged 24 hours (`--retention-hours`). The oldest rows go first. One million spans with 13 attributes each take about 620 MB. Under load the table can be up to 5% over the cap for a moment.

### Other changes

- `--redact` covers links, resource attributes and the search: a hidden attribute cannot be searched, so nobody can confirm a guess.
- gzip request bodies over HTTP and gRPC, up to 32 MiB unpacked.
- Text from telemetry can no longer run as script in the web UI.
- `SIGTERM` closes the database cleanly.
- The numbers at the top of the dashboard and in `--top` are the rows stored now, so they survive a restart and go down with retention: `*_stored` in `/api/overview` and `/health`. `*_ingested` there and in `/metrics` still count from the start of the process.
- `server --help` and `restore --help` print the help, also as `docker run --rm <image> --help`.
- A database of 0.1.7 is upgraded when it is opened. Going back to 0.1.7 works, but spans written by 0.1.7 after that are not searchable.

### Measured

On an Apple Silicon laptop, one client sending OTLP/HTTP JSON in batches, 18 spans per trace, 8 span and 5 resource attributes each:

| | 0.1.7 | this fork |
|---|---:|---:|
| Ingest up to 1,000,000 spans | 32,000 spans/s | 35,100 spans/s |
| Slowest request meanwhile | 74 ms | 90 ms |
| Database size at 1,000,000 spans | 526 MB | 629 MB |
| Ingest at the 1,000,000 cap, oldest spans pruned meanwhile | not measured | 19,900 spans/s, slowest request 135 ms |
| Search at 1,000,000 spans (12 kinds) | no search | median 0.3 to 2.9 ms, slowest 3.2 ms |

Ingest is faster in spite of the index because spans are now written with prepared statements.

`python3 tools/bloodhound_bench.py ./target/bloodhound --spans 1000000` repeats it. `tools/bloodhound_trace_probe.py`, `tools/bloodhound_ui_check.mjs` (headless Chrome) and `tools/docker_check.sh` are the tests for the above.

## Highlights

- **OTLP/gRPC (`:4317`) & OTLP/HTTP JSON + Protobuf (`:4318`):** Plug-and-play ingestion for `POST /v1/{traces,metrics,logs}` (`application/json` & `application/x-protobuf`) and standard OTLP/gRPC over HTTP/2 (`TraceService/Export`, `MetricsService/Export`, `LogsService/Export` with `grpc-status` trailers via `--grpc-listen 127.0.0.1:4317` or shared on `:4318`) — decoded by a pure `caps: []` wire parser with constant-time Bearer `--ingest-token` auth. Works out of the box with Bloodstack daemons **and** stock Go, Rust, Python, Java, .NET, and Node OpenTelemetry SDKs.
- **HDR Latency Percentiles (`pkg/hdr`, `caps: []`):** Fixed-memory 22.5 KiB log-linear HDR histograms (`0..255 µs` 1 µs exact, `<=0.39%` relative error up to 268 s) computing real **P50 / P95 / P99** per service (`/api/overview`), per endpoint (`/api/endpoints`), and in Prometheus `/metrics` (`bloodhound_service_latency_us`).
- **Non-Blocking HTTP & HTTPS (`tls.Tls` + `std.sys.Dns`) Scraping, Monitors & Webhooks:** Resolves real DNS hostnames (`https://demo.bloodstack.org/health`) and IPs, runs plain-HTTP scrapes and synthetic monitors asynchronously on the `std.sys.Poll` reactor (zero A→B→A re-entrant OTLP deadlocks, bounded 3s read timeouts), supports HTTPS (`--ca-cert` or OS roots), evaluates error-rate rules (`[[alerts]]`), and dispatches deduplicated `firing → resolved` JSON webhooks.
- **`b4` (`4+2` RS) Cold Snapshot Archiving & Restore CLI:** Checkpoints the `bsqlite` WAL, hashes the snapshot with BLAKE3-128, and uploads `<bucket>/bloodhound-<ts>.sqlite` + `latest.json` via AWS-LC `AWS4-HMAC-SHA256` SigV4 (`--snapshot-interval-sec` or `POST /api/snapshot`). Restore any snapshot fail-closed with `bloodhound restore --b4 ...` (verifies SQLite 3 magic + BLAKE3-128).
- **Ed25519 Peer mTLS 1.3 Federation:** Mutually-authenticated `MTLS1`/`AUTH1`/`OK` TLS 1.3 server enforcement (`--peer-ca`) and multi-collector fleet rollup (`GET /api/federation`, `--federation-peers`), wire-compatible with `bloodrow`, `bloodpact`, and `b4`.
- **Fail-Closed Public Read-Only Mode (`--readonly-ui`), `--redact`, `--ingest-listen` & `--base-path`:** Expose a public live observability console behind `bloodbal`/`bloodmist` (e.g. `--readonly-ui --redact --base-path /observability --ingest-listen 127.0.0.1:4319`) with `READ-ONLY UI` + `REDACTED` badges, automatic scrubbing of loopback/private IPs, ports, `unix:` sockets, filesystem paths, query strings, and auth tokens, 30s idle/slowloris eviction, strict `403`/`401` write gating on the public listener, and a dedicated internal-only OTLP ingest listener.
- **Embedded `blood-web` Dashboard & `--top` TUI:** Time-range picker (`15m / 1h / 6h / 24h`), interactive pure-SVG time-series charts (Span Throughput & Errors, HDR Latency P50/P95/P99 over time, and Prometheus Metric min/avg/max via `/api/timeseries`), indented parent→child **Distributed Trace Waterfall** with clickable span attributes inspector, Metrics, Logs with live `EventSource` SSE streaming toggle, Monitors & Alerts, `bloodhound query`, and live `bloodhound --top`.

## Measured Performance (`bloodwrk`, Apple Silicon, `--opt 3 --lto thin`)

| Workload | Throughput | P50 / P95 Latency | Notes |
|---|---:|---:|---|
| `GET /health` (`c=8, t=2`) | **46,151 req/s** | `147 µs` / `299 µs` | `337 µs` P99, 0 errors |
| `POST /v1/traces` (`c=4, t=2`, 1 span/req) | **3,981 req/s** | `145 µs` / `267 µs` | Live `bsqlite` WAL commit per request, 0 errors |

## Quickstart

```sh
# 1. Check, lint (0 findings), test, and build target/bloodhound
./scripts/build.sh

# 2. Run single-binary observability server (HTTP :4318 + OTLP/gRPC :4317)
./target/bloodhound server --config examples/bloodhound.toml --grpc-listen 127.0.0.1:4317

# 3. Or run in public read-only UI mode behind a reverse proxy (with b4 cold archiving)
./target/bloodhound server --listen 127.0.0.1:4318 --base-path /observability \
  --readonly-ui --ingest-token "$BH_TOKEN" \
  --b4 http://127.0.0.1:9000 --b4-bucket bloodhound-snapshots --snapshot-interval-sec 300

# 4. Restore the latest BLAKE3-verified cold snapshot from b4
./target/bloodhound restore --b4 http://127.0.0.1:9000 --b4-bucket bloodhound-snapshots \
  --b4-access-key b4admin --b4-secret-key b4secret --data ./restored_data

# 5. Point any Bloodstack service (or any OTel SDK) at bloodhound
OTEL_EXPORTER_OTLP_ENDPOINT=http://127.0.0.1:4318/v1/traces \
  ./target/bloodmist --config config/workers.toml --port 8080

# 6. Open http://127.0.0.1:4318/ or inspect from the terminal:
./target/bloodhound --top --target 127.0.0.1:4318
./target/bloodhound query endpoints --target 127.0.0.1:4318

# 7. Run the 17-part E2E observability probe (incl. OTLP/gRPC, HTTP/protobuf & --redact hardening)
python3 tools/bloodhound_probe.py ./target/bloodhound
```

## License

MIT — Copyright (c) 2026 Matt Croydon. Part of [Bloodstack](https://bloodstack.org).

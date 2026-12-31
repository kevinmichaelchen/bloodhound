# bloodhound

**Pure-Blood observability, distributed tracing, HDR latency percentiles, metrics, logs & alerting** (`Blood 0.0.28`, `0 unsafe`, `0` lint findings, MIT licensed) — a small, powerful Datadog-in-a-box built for [Bloodstack](https://bloodstack.org).

Replaces Prometheus + Grafana + Tempo + Loki + Alertmanager with a **single native binary** backed by pure-Blood SQLite 3 (`bsqlite`), statically-linked **AWS-LC TLS 1.3 & Ed25519 Peer mTLS**, multiplexed **HTTP/2 (`h2`/`h2c`)**, **`b4` (`4+2` RS) cold snapshot archiving**, an embedded **`blood-web` dashboard**, and a live **`--top` TUI**.

*(Note: `bloodhound` is a Bloodstack observability server — unrelated to SpecterOps's Active Directory security tool.)*

## Highlights

- **OTLP/HTTP JSON Receiver (`:4318`):** Plug-and-play ingestion for `POST /v1/traces`, `POST /v1/metrics`, and `POST /v1/logs` (plus NDJSON logs) with constant-time Bearer `--ingest-token` authentication. Works out of the box with `bloodbal`, `bloodmist`, `bloodkey`, `b4`, `bloodrow`, `bloodpact`, and any standard OpenTelemetry SDK.
- **HDR Latency Percentiles (`pkg/hdr`, `caps: []`):** Fixed-memory 22.5 KiB log-linear HDR histograms (`0..255 µs` 1 µs exact, `<=0.39%` relative error up to 268 s) computing real **P50 / P95 / P99** per service (`/api/overview`), per endpoint (`/api/endpoints`), and in Prometheus `/metrics` (`bloodhound_service_latency_us`).
- **HTTP & HTTPS (`tls.Tls`) Prometheus Scraping, Monitors & Webhooks:** Periodically scrapes `http://` and `https://` Prometheus `0.0.4` endpoints (`[[scrape]]`, `--ca-cert`), probes synthetic monitors (`[[monitors]]`), evaluates error-rate rules (`[[alerts]]`), and dispatches deduplicated `firing → resolved` JSON webhooks.
- **`b4` (`4+2` RS) Cold Snapshot Archiving:** Checkpoints the `bsqlite` WAL, hashes the snapshot with BLAKE3-128, and uploads `<bucket>/bloodhound-<ts>.sqlite` + `latest.json` via AWS-LC `AWS4-HMAC-SHA256` SigV4 on schedule (`--snapshot-interval-sec`) or on-demand (`POST /api/snapshot`).
- **Ed25519 Peer mTLS 1.3 Federation:** Mutually-authenticated `MTLS1`/`AUTH1`/`OK` TLS 1.3 server enforcement (`--peer-ca`) and multi-collector fleet rollup (`GET /api/federation`, `--federation-peers`), wire-compatible with `bloodrow`, `bloodpact`, and `b4`.
- **Fail-Closed Public Read-Only Mode (`--readonly-ui`):** Expose a public live observability console for `bloodmist` clusters (`/` with `READ-ONLY UI` badge, `/api/overview`, `/api/endpoints`, `/api/traces`, `/api/logs/stream`) while rejecting unauthenticated writes (`403` if no `ingest_token` is set, `401` on invalid Bearer tokens).
- **Embedded `blood-web` Dashboard & `--top` TUI:** Services + HDR Endpoints table, interactive **Distributed Trace Waterfall** viewer, Metrics, correlated Logs + SSE stream, Monitors & Alerts, Federation view, `bloodhound query`, and live `bloodhound --top`.

## Quickstart

```sh
# 1. Check, lint (0 findings), test, and build target/bloodhound
./scripts/build.sh

# 2. Run single-binary observability server on http://127.0.0.1:4318
./target/bloodhound server --config examples/bloodhound.toml

# 3. Or run in public read-only UI mode for a Bloodmist cluster (with b4 cold archiving)
./target/bloodhound server --listen 127.0.0.1:4318 --readonly-ui --ingest-token "$BH_TOKEN" \
  --b4 http://127.0.0.1:9000 --b4-bucket bloodhound-snapshots --snapshot-interval-sec 300

# 4. Point any Bloodstack service (or any OTel SDK) at bloodhound
OTEL_EXPORTER_OTLP_ENDPOINT=http://127.0.0.1:4318/v1/traces \
  ./target/bloodmist --config config/workers.toml --port 8080

# 5. Open http://127.0.0.1:4318/ or inspect from the terminal:
./target/bloodhound --top --target 127.0.0.1:4318
./target/bloodhound query endpoints --target 127.0.0.1:4318

# 6. Run the 11-part E2E observability probe
#    (OTLP traces/waterfall, HDR percentiles, Prom scrape, logs, webhooks, H2, b4 SigV4, HTTPS TLS 1.3, Ed25519 mTLS federation, readonly-ui)
python3 tools/bloodhound_probe.py ./target/bloodhound
```

## License

MIT — Copyright (c) 2026 Matt Croydon. Part of [Bloodstack](https://bloodstack.org).

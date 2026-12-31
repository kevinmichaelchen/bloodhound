# bloodhound

**Pure-Blood observability, distributed tracing, metrics, logs & alerting** (`Blood 0.0.28`, `0 unsafe`, `0` lint findings, MIT licensed) — a small, powerful Datadog-in-a-box built for [Bloodstack](https://bloodstack.org).

Replaces Prometheus + Grafana + Tempo + Loki + Alertmanager with a **single native binary** backed by pure-Blood SQLite 3 (`bsqlite`), statically-linked **AWS-LC TLS 1.3**, multiplexed **HTTP/2 (`h2`/`h2c`)**, an embedded **`blood-web` dashboard**, and a live **`--top` TUI**.

*(Note: `bloodhound` is a Bloodstack observability server — unrelated to SpecterOps's Active Directory security tool.)*

## Highlights

- **OTLP/HTTP JSON Receiver (`:4318`):** Plug-and-play ingestion for `POST /v1/traces`, `POST /v1/metrics`, and `POST /v1/logs` (plus NDJSON logs) with constant-time Bearer `--ingest-token` authentication. Works out of the box with `bloodbal`, `bloodmist`, `bloodkey`, `b4`, `bloodrow`, `bloodpact`, and any standard OpenTelemetry SDK.
- **Prometheus `/metrics` Scraper & Self-Observability:** Periodically scrapes Prometheus `0.0.4` endpoints (`[[scrape]]`) into `bsqlite` and exposes its own `/metrics` counters.
- **Synthetic Monitors, Alert Rules & Webhooks:** Built-in HTTP/JSON synthetic health checks (`[[monitors]]`) and service error-rate threshold rules (`[[alerts]]`) with transition deduplication (`ok → pending → firing → resolved`) dispatching JSON webhooks.
- **Embedded `blood-web` Dashboard (`GET /`):** Self-contained Services & Golden Signals view, interactive **Distributed Trace Waterfall** viewer, Metrics table, correlated Logs explorer (plus `GET /api/logs/stream` SSE), and Monitors & Alert History — zero Node, React, or Grafana required.
- **Bounded `bsqlite` Storage:** Genuine `.sqlite` database on disk with WAL mode, indexed queries, and automatic TTL + max-row retention pruning (`--retention-hours`, `--max-rows`).
- **HTTP/2 (`h2` ALPN & `h2c`), AWS-LC TLS 1.3 & `--top` TUI:** Statically-linked `tls.awslc` (zero dynamic `libssl`/`libcrypto` links), `bloodhound query`, and live `bloodhound --top` terminal dashboard.

## Quickstart

```sh
# 1. Check, lint (0 findings), test, and build target/bloodhound
./scripts/build.sh

# 2. Run single-binary observability server on http://127.0.0.1:4318
./target/bloodhound server --config examples/bloodhound.toml

# 3. Point any Bloodstack service (or any OTel SDK) at bloodhound
OTEL_EXPORTER_OTLP_ENDPOINT=http://127.0.0.1:4318/v1/traces \
  ./target/bloodmist --config config/workers.toml --port 8080

# 4. Open the embedded dashboard at http://127.0.0.1:4318/
#    or inspect from the terminal:
./target/bloodhound --top --target 127.0.0.1:4318
./target/bloodhound query overview --target 127.0.0.1:4318

# 5. Run the 7-part E2E observability probe (OTLP traces/waterfall, Prom scrape, logs, webhooks, H2)
python3 tools/bloodhound_probe.py ./target/bloodhound
```

## License

MIT — Copyright (c) 2026 Matt Croydon. Part of [Bloodstack](https://bloodstack.org).

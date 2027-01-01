# Bloodhound Roadmap

## v0.1.0 — Single-Binary Observability Engine ✅
- [x] Pure sans-I/O OTLP/HTTP JSON (traces, metrics, logs), Prometheus 0.0.4, and NDJSON parsers (`pkg/otlp`, `caps: []`)
- [x] Deduplicated alert & synthetic monitor state machine (`pkg/alert`, `caps: []`)
- [x] Embedded `bsqlite` SQLite 3 storage engine with Golden Signals aggregation, waterfall queries, and TTL/max-row pruning (`pkg/store`)
- [x] Non-blocking HTTP/1.1 + HTTP/2 (`h2`/`h2c`) + statically-linked AWS-LC TLS 1.3 server with Prometheus scraper, synthetic HTTP monitors, webhook alerting, SSE log tail, and embedded `blood-web` UI (`pkg/server`)
- [x] CLI (`server`, `query`, `--top` live TUI), 7-part E2E probe suite, and dual-OS GitHub Actions CI + Release

## v0.1.1 — Scale-Up & Deep Bloodstack Integration ✅
- [x] **`b4` (`4+2` RS) cold snapshot/archive shipping** (`pkg/server/b4_archive.blood`): AWS-LC SigV4 (`crypto.awslc`) + BLAKE3-128 checksummed `.sqlite` snapshot + `latest.json` manifest upload on schedule (`snapshot_interval_sec`) and on-demand (`POST /api/snapshot`)
- [x] **HDR histogram latency percentiles (P50/P95/P99)** per service & endpoint (`pkg/hdr`, `caps: []`): fixed-memory 22.5 KiB log-linear HDR histograms powering `/api/overview`, `/api/endpoints`, Prometheus `/metrics` (`bloodhound_service_latency_us`), and the embedded `blood-web` UI
- [x] **HTTPS (`tls.Tls`) scraping & synthetic monitoring targets + Ed25519 Peer mTLS 1.3 federation** (`pkg/server/peer_mtls.blood`): TLS 1.3 client with custom `--ca-cert` support plus `MTLS1`/`AUTH1`/`OK` Ed25519 Peer mTLS server enforcement and `GET /api/federation` fleet rollup
- [x] **Fail-closed public read-only observability mode (`--readonly-ui`)** for `bloodmist` clusters: public dashboard, Golden Signals, HDR percentiles, waterfalls, and SSE log tail with strict Bearer-token gating (`403`/`401`) on all write endpoints (`POST /v1/*`, `POST /api/snapshot`)

## v0.1.2 — DNS Resolution, Cold Restore CLI, Public Hardening & UI Polish ✅
- [x] **Real DNS resolution (`std.sys.Dns.resolve`)** in `pkg/server/http_client.blood` & `peer_mtls.blood` for scraping and monitoring real public hostnames (`https://demo.bloodstack.org/health`, etc.)
- [x] **Cold archive restore CLI (`bloodhound restore --b4 ...`):** Downloads `latest.json` + `.sqlite` via AWS-LC SigV4, verifies SQLite 3 magic and BLAKE3-128 integrity digest fail-closed
- [x] **Public `--readonly-ui` & reverse-proxy hardening:** `--base-path /observability` prefix routing, 30s idle/slowloris connection eviction, `/api/federation` auth redaction in `--readonly-ui`, and `X-Content-Type-Options: nosniff` + `X-Frame-Options: DENY` headers
- [x] **Embedded UI polish:** Indented parent→child trace waterfall tree with clickable span attribute inspector, live `EventSource` SSE log streaming toggle, and pure-SVG P50/P95/P99 latency bars

## v0.1.3 — Non-Blocking Poll Outbound Probes & Bounded Read Timeouts ✅
- [x] **Non-blocking `std.sys.Poll` outbound HTTP scrapes & synthetic monitors (`pkg/server/server.blood`):** Eliminates re-entrant A→B→A OTLP deadlocks when a monitored or scraped Bloodstack daemon pushes OTLP spans back to `bloodhound` during request handling
- [x] **Bounded 3-second `Poll` read timeouts (`pkg/server/http_client.blood`):** Prevents stalled upstream targets, webhooks, or `b4` endpoints from ever blocking the server or CLI
- [x] **13-part E2E probe suite (`tools/bloodhound_probe.py`):** Added Probe 13 verifying a re-entrant monitored daemon synchronously exporting OTLP spans back to `bloodhound` mid-request without deadlocking

## v0.1.4 — Time-Range Picker, Pure-SVG Time-Series Charts & Non-Blocking Response Writes ✅
- [x] **Time-range picker & pure-SVG time-series charts (`15m / 1h / 6h / 24h`):** Added `GET /api/timeseries` (bucketed SQLite span throughput/errors/HDR P50/P95/P99 + scraped Prometheus metric min/avg/max series) and interactive responsive SVG line/area charts on both Services and Metrics tabs with per-service and per-metric filtering
- [x] **Hardened non-blocking HTTP response writer (`pkg/server/server.blood`):** Added bounded `std.sys.Poll` writable wait in `write_all_fd` on `WouldBlock`/`EAGAIN`, eliminating truncated HTML/JS responses behind reverse proxies
- [x] **Embedded UI fixes & `node --check` CI gate (`pkg/server/ui.blood`, `tools/bloodhound_probe.py`):** Replaced `$`/`$$` JS selectors (preventing Blood `$$` interpolation collapse), fixed span attribute inspector (`attributes`), added `<- Console` navigation link when `--base-path` is set, graceful demo-mode Federation handling, and `14/14` wire probes

## v0.1.5 — OTLP Protobuf (gRPC `:4317` & HTTP/Protobuf `:4318`) + CDN Cache-Busting ✅
- [x] **Pure-Blood sans-I/O OTLP Protobuf v1 wire decoder (`pkg/otlp/proto.blood`, `caps: []`):** Decodes `ExportTraceServiceRequest`, `ExportMetricsServiceRequest` (Gauge, Sum, Histogram, double & int64), and `ExportLogsServiceRequest` plus gRPC length-prefixed framing with zero FFI and zero external dependencies
- [x] **Dual OTLP Protobuf transport (`pkg/server/server.blood`, `pkg/config/config.blood`):** Supports both **OTLP/HTTP Protobuf** (`Content-Type: application/x-protobuf` on `:4318`) and **OTLP/gRPC over HTTP/2** (`application/grpc` with `grpc-status` / `grpc-message` HTTP/2 trailers on `:4318` or a dedicated `--grpc-listen 127.0.0.1:4317` port) so stock Go, Rust, Python, Java, .NET, and Node OTel SDKs work out of the box
- [x] **Versioned asset cache-busting & `Cache-Control` headers (`pkg/server/ui.blood`, `pkg/server/server.blood`):** Emits `/app.js?v=<version>` with `immutable` caching and `no-cache, no-store` on HTML and unversioned `/app.js` so Cloudflare/CDN edges never serve stale dashboard JS after upgrades
- [x] **16-part E2E probe suite (`tools/bloodhound_probe.py`):** Added Probes 15 & 16 verifying `application/x-protobuf` and live HTTP/2 `h2c` gRPC TraceService/MetricsService/LogsService export, `grpc-status: 0`/`16` trailers, and 5-byte gRPC responses

## v0.1.6 — Public Telemetry Redaction (`--redact`) & Split Read-Only/Ingest Listener (`--ingest-listen`) ✅
- [x] **Pure-Blood public redaction engine (`pkg/otlp/redact.blood`, `caps: []`, `--redact`):** Automatically scrubs loopback/RFC 1918 IPs, internal ports, `unix:` socket paths, filesystem paths, URL query strings, and sensitive auth/secret keys across `/api/monitors`, `/api/alerts`, `/api/metrics`, `/api/traces/:id`, `/api/logs`, SSE log streams, and `/health`
- [x] **Two-layer public read-only hardening (`--ingest-listen` + `--readonly-ui`):** Separates the public read-only UI/query listener (`--listen`, strictly `403` on all writes, hides Federation tab, shows `READ-ONLY UI` + `REDACTED` badges) from a dedicated internal loopback-only OTLP ingest listener (`--ingest-listen`, exposes ONLY OTLP HTTP/gRPC ingest + `/health`)
- [x] **17-part E2E probe suite (`tools/bloodhound_probe.py`):** Added Probe 17 verifying 403 public write rejection, 404 UI rejection on `--ingest-listen`, and full scrubbing of IPs, Unix sockets, Bearer tokens, and query strings

## v0.1.7 — Non-Blocking Outbound Send & Multi-Read Socket Drain ✅ (Current)
- [x] **Non-blocking bounded `Poll` writes (`pkg/server/http_client.blood`, `pkg/server/server.blood`):** Switched outbound HTTP exchanges (including multi-MB `b4` cold archive snapshot PUTs and synthetic/scrape `start_outbound_http`) to non-blocking `set_nonblocking(sock, true)` *before* `send_from` with a bounded `Poll` `Writable`+`Readable` deadline — eliminating A→B→A mutual deadlocks with monitored/OTLP-exporting `b4` gateways
- [x] **Bounded multi-chunk client `Readable` drain (`pkg/server/server.blood`):** Drains up to 256 KiB per `Poll` wakeup until `WouldBlock`/EOF so large batched OTLP JSON/Protobuf payloads are never left partially buffered on edge-triggered pollers

## Next Up (Prioritized Backlog)
- [ ] **1. Rich trace/log search & generalized metric/P99 alerting:** Filter traces by `min_duration_ms` (this fork already filters by `service`, `status=error`, time and attributes) and search logs; alert on any scraped metric or P99 threshold with Slack/Discord/email webhook templates
- [ ] **2. Built-in host/process metrics (`--host-metrics`):** Collect CPU, RAM, load, disk, and open FDs from `/proc` (Linux) and `sysctl` (macOS) without running `node_exporter`
- [ ] **3. Downsampled rollups (`1m` / `1h` SQLite buckets):** Keep 30+ days of compact dashboard history alongside short raw-row retention
- [ ] PromQL range-query subset (`rate()`, `histogram_quantile()`, label matchers)
- [ ] Native Blood-to-Wasm (`wasm32`) zero-JS dashboard island replacing the embedded client script
- [ ] Multi-region `bloodhound` fleet alert correlation & PagerDuty/Slack native webhook templates

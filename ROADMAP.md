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

## Future Backlog
- [ ] OTLP/gRPC (protobuf over HTTP/2 on `:4317`) receiver alongside OTLP/HTTP JSON (`:4318`)
- [ ] PromQL range-query subset (`rate()`, `histogram_quantile()`, label matchers)
- [ ] Native Blood-to-Wasm (`wasm32`) zero-JS dashboard island replacing the embedded ~6 KB client script
- [ ] Multi-region `bloodhound` fleet alert correlation & PagerDuty/Slack native webhook templates

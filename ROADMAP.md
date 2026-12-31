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

## Future Ideas
- [ ] OTLP/gRPC (protobuf over HTTP/2) receiver alongside OTLP/HTTP JSON
- [ ] PromQL range-query subset & SVG sparkline charts in embedded `blood-web` UI
- [ ] Cold snapshot restore CLI (`bloodhound restore --b4 ...`)

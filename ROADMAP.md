# Bloodhound Roadmap

## v0.1.0 — Single-Binary Observability Engine ✅
- [x] Pure sans-I/O OTLP/HTTP JSON (traces, metrics, logs), Prometheus 0.0.4, and NDJSON parsers (`pkg/otlp`, `caps: []`)
- [x] Deduplicated alert & synthetic monitor state machine (`pkg/alert`, `caps: []`)
- [x] Embedded `bsqlite` SQLite 3 storage engine with Golden Signals aggregation, waterfall queries, and TTL/max-row pruning (`pkg/store`)
- [x] Non-blocking HTTP/1.1 + HTTP/2 (`h2`/`h2c`) + statically-linked AWS-LC TLS 1.3 server with Prometheus scraper, synthetic HTTP monitors, webhook alerting, SSE log tail, and embedded `blood-web` UI (`pkg/server`)
- [x] CLI (`server`, `query`, `--top` live TUI), 7-part E2E probe suite, and dual-OS GitHub Actions CI + Release

## v0.2.0 — Scale-Up & Deep Bloodstack Integration (Next)
- [ ] `b4` (`4+2` RS) cold snapshot/archive shipping for long-term trace & metric retention
- [ ] HDR histogram latency percentiles (P50/P95/P99) per service & endpoint via `bloodwrk/pkg/stats`
- [ ] HTTPS (`tls.Tls`) scraping & synthetic monitoring targets + Ed25519 Peer mTLS federation
- [ ] Optional live public read-only observability integration (`--readonly-ui`) for `bloodmist` clusters

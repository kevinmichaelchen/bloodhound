---
title: HTTP API
description: The addresses that return stored data as JSON.
icon: globe
---

All of them are on port `4318`.

| Address | Returns |
|---|---|
| `GET /api/traces` | traces that match a search |
| `GET /api/traces/<id>` | the spans of one trace, with `attributes`, `resource` and `links` |
| `GET /api/overview` | numbers per service, and the stored totals |
| `GET /api/endpoints` | latency and errors per service and operation |
| `GET /api/metrics` | the newest metric samples |
| `GET /api/logs` | the newest log records |
| `GET /api/logs/stream` | new log records as server-sent events |
| `GET /health` | state, version and the stored totals |
| `GET /metrics` | bloodhound's own numbers for Prometheus |

## Search traces

| Parameter | Meaning |
|---|---|
| `attr` | `key=value`, URL-encoded, up to 16 times. Numbers and booleans are written as in JSON (`200`, `true`). |
| `service` | a service that takes part in the trace |
| `status=error` | traces with a failed span |
| `since`, `until` | start of the trace, in Unix milliseconds |
| `limit` | default 50, at most 200 |

```json
{"traces":[{"trace_id":"0af7651916cd43dd8448eb211c80319c","service":"web","name":"web.call","spans":2,"errors":1,"duration_us":6000,"status_code":2,"ts_ms":1700000000000}]}
```

A wrong parameter gets a 400.

## Totals

`spans_stored`, `metrics_stored`, `logs_stored` and `alerts_stored` say how many rows are in the database now. `spans_ingested` and the like count from the start of the process.

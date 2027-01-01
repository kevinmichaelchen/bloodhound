---
title: Send data
description: Which ports and formats bloodhound takes.
icon: plug
---

Any OpenTelemetry SDK or collector can send to bloodhound.

| Protocol | Port | Path |
|---|---|---|
| OTLP/gRPC | `4317` | the standard `Export` calls for traces, metrics and logs |
| OTLP/HTTP, protobuf or JSON | `4318` | `/v1/traces`, `/v1/metrics`, `/v1/logs` |

Request bodies may be compressed with gzip, up to 32 MiB unpacked.

## Send a trace by hand

```sh
NOW=$(date +%s)
curl http://127.0.0.1:4318/v1/traces -H 'Content-Type: application/json' -d '{
  "resourceSpans": [{
    "resource": {"attributes": [{"key": "service.name", "value": {"stringValue": "web"}}]},
    "scopeSpans": [{"spans": [{
      "traceId": "0af7651916cd43dd8448eb211c80319c",
      "spanId": "b7ad6b7169203331",
      "name": "GET /orders",
      "startTimeUnixNano": "'$NOW'000000000",
      "endTimeUnixNano": "'$NOW'005000000",
      "attributes": [{"key": "app.org.id", "value": {"stringValue": "org_1"}}]
    }]}]
  }]
}'
```

Then open <http://127.0.0.1:4318/#trace=0af7651916cd43dd8448eb211c80319c>. An address with `#trace=` and a trace ID always opens that trace, so you can put it in your own logs.

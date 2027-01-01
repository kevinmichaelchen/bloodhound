---
title: Get started
description: See the traces, metrics and logs of your app on your own machine, with one container or one binary.
icon: rocket
---

bloodhound receives OpenTelemetry data, keeps it in one SQLite file and shows it in a web UI.

![A trace with six spans in the web UI, below the number of stored spans, metrics and logs](/bloodhound/trace.webp)

## Start it

:::steps
### Run the container

```sh
docker run -d --name bloodhound \
  -p 127.0.0.1:4317:4317 -p 127.0.0.1:4318:4318 \
  -v bloodhound-data:/data \
  ghcr.io/kevinmichaelchen/bloodhound:0.1.7-fork.2
```

### Point your app at it

```sh
export OTEL_EXPORTER_OTLP_ENDPOINT=http://127.0.0.1:4318
export OTEL_EXPORTER_OTLP_PROTOCOL=http/protobuf
```

### Open the web UI

Go to <http://127.0.0.1:4318/>.
:::

> [!WARNING]
> There is no login. Keep the ports on `127.0.0.1` as above, or read [Operations](./operations.md) before you open them to others.

## With Compose

```yaml title="compose.yaml"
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

## Without Docker

Binaries for macOS arm64, Linux x86_64 and Linux arm64 are on the [releases page](https://github.com/kevinmichaelchen/bloodhound/releases), with SHA-256 checksums. The Linux ones need glibc 2.38 or newer, as in Ubuntu 24.04 and Debian 13.

```sh
./bloodhound server --grpc-listen 127.0.0.1:4317 --data ./bloodhound_data
```

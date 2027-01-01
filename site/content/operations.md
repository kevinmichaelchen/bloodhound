---
title: Operations
description: How long data is kept, and how to open bloodhound to others.
icon: settings
---

## Retention

Data is kept for 24 hours and up to 1,000,000 rows per table. The oldest rows go first.

```sh
bloodhound server --retention-hours 72 --max-rows 200000
```

One million spans with 13 attributes each take about 620 MB. Under load, the table can be up to 5% over the cap for a moment.

## Open it to others

| Option | Effect |
|---|---|
| `--ingest-token TOKEN` | senders need this bearer token |
| `--readonly-ui` | the public port refuses writes |
| `--ingest-listen 127.0.0.1:4319` | a separate port that only takes data |
| `--redact` | hides private addresses, paths, query strings and tokens |
| `--base-path /observability` | serves the UI below a path, behind a proxy |
| `--tls-cert`, `--tls-key` | serves HTTPS |

None of these is a login for readers. Put a proxy with one in front if the data is private.

## The container

It runs as user `65532` without a shell, and works with `--read-only --cap-drop ALL`. A bind mount for `/data` must be writable for that user. The health check is built in.

## Backup and updates

Everything is in `bloodhound.sqlite` in the data folder. Stop the server before you copy it. `SIGTERM`, which `docker stop` sends, closes it cleanly.

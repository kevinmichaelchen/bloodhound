---
title: Command line
description: The commands of the bloodhound binary.
icon: terminal
---

| Command | What it does |
|---|---|
| `bloodhound server` | receives data and serves the web UI |
| `bloodhound query traces` | searches traces |
| `bloodhound query trace <id>` | prints one trace |
| `bloodhound query health` | prints the state of a running server |
| `bloodhound --top` | shows a live summary in the terminal |
| `bloodhound restore` | restores a snapshot from b4 storage |
| `bloodhound --help` | lists every option |

`query` and `--top` talk to `127.0.0.1:4318`. Use `--target host:port` for another server.

In the container, options after the image name are added to the server's own:

```sh
docker run --rm ghcr.io/kevinmichaelchen/bloodhound:0.1.7-fork.2 --help
```

## Search options

`query traces` takes `--attr key=value` any number of times, `--service`, `--errors`, `--since`, `--until` and `--limit`. Times are an age such as `90s`, `15m`, `6h` or `2d`, or Unix milliseconds.

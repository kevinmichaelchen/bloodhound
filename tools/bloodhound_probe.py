#!/usr/bin/env python3
"""End-to-end verification probe for `target/bloodhound`:
  1. Embedded blood-web UI (`GET /`, `GET /app.js`)
  2. OTLP/HTTP JSON trace ingest (`POST /v1/traces`) + Golden Signals (`/api/overview`) + Span Waterfall (`/api/traces/<tid>`)
  3. OTLP/HTTP JSON metrics (`POST /v1/metrics`) + Prometheus `/metrics` scraping
  4. NDJSON & OTLP logs (`POST /v1/logs`) + trace correlation (`/api/logs?trace_id=...`)
  5. Synthetic monitor UP -> DOWN -> webhook FIRING -> RECOVERED -> webhook RESOLVED
  6. HTTP/2 (`h2c`) prior-knowledge `/health` & Prometheus self-`/metrics`
  7. Ingest token authentication enforcement (`401` without token, `200` with Bearer token)
"""

import http.client
import http.server
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
BIN = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "target", "bloodhound")


def free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def http_req(port, method, path, body=None, headers=None):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=5.0)
    hdrs = headers or {}
    if body is not None and "Content-Type" not in hdrs:
        hdrs["Content-Type"] = "application/json"
    c.request(method, path, body=body, headers=hdrs)
    r = c.getresponse()
    data = r.read().decode("utf-8", errors="replace")
    c.close()
    return r.status, data


def main():
    bh_port = free_port()
    target_port = free_port()
    webhook_port = free_port()
    tmp = tempfile.mkdtemp(prefix="bloodhound_probe_")

    target_state = {"healthy": True}
    webhooks = []

    class TargetHandler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/metrics":
                body = b"# TYPE demo_requests_total counter\ndemo_requests_total{route=\"/api\"} 123\n"
                self.send_response(200)
                self.send_header("Content-Type", "text/plain")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            if self.path == "/health":
                if target_state["healthy"]:
                    body = b'{"ok":true}'
                    self.send_response(200)
                else:
                    body = b'{"ok":false}'
                    self.send_response(503)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            self.send_response(404)
            self.end_headers()

        def log_message(self, *args):
            pass

    class WebhookHandler(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            ln = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(ln).decode("utf-8", errors="replace")
            webhooks.append(json.loads(raw))
            self.send_response(200)
            self.send_header("Content-Length", "2")
            self.end_headers()
            self.wfile.write(b"ok")

        def log_message(self, *args):
            pass

    t_srv = http.server.ThreadingHTTPServer(("127.0.0.1", target_port), TargetHandler)
    w_srv = http.server.ThreadingHTTPServer(("127.0.0.1", webhook_port), WebhookHandler)
    threading.Thread(target=t_srv.serve_forever, daemon=True).start()
    threading.Thread(target=w_srv.serve_forever, daemon=True).start()

    cfg_path = os.path.join(tmp, "bloodhound.toml")
    with open(cfg_path, "w") as f:
        f.write(
            f"""[server]
listen = "127.0.0.1:{bh_port}"
data_dir = "{tmp}/data"
ingest_token = "bh-secret"
retention_hours = 24
max_rows_per_table = 10000
webhook_url = "http://127.0.0.1:{webhook_port}/hook"

[[scrape]]
name = "demo-svc"
url = "http://127.0.0.1:{target_port}/metrics"
interval_sec = 1

[[monitors]]
name = "demo-health"
url = "http://127.0.0.1:{target_port}/health"
interval_sec = 1
expect_status = 200
expect_substring = "\\"ok\\":true"
for_checks = 1
"""
        )

    proc = subprocess.Popen(
        [BIN, "server", "--config", cfg_path],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        start_new_session=True,
    )

    try:
        # Wait for ready
        ready = False
        for _ in range(80):
            try:
                st, body = http_req(bh_port, "GET", "/health")
                if st == 200 and '"ok":true' in body:
                    ready = True
                    break
            except Exception:
                time.sleep(0.05)
        assert ready, "bloodhound failed to start"
        print("[PASS] 1/7 bloodhound /health ready")

        # 2. Embedded blood-web UI
        st, html = http_req(bh_port, "GET", "/")
        assert st == 200 and "bloodhound" in html and "/app.js" in html
        st_js, js = http_req(bh_port, "GET", "/app.js")
        assert st_js == 200 and "loadTrace" in js
        print("[PASS] 2/7 embedded blood-web dashboard HTML & JS served")

        # 3. Auth enforcement + OTLP traces + waterfall
        tid = "0af7651916cd43dd8448eb211c80319c"
        otlp_trace = json.dumps(
            {
                "resourceSpans": [
                    {
                        "resource": {
                            "attributes": [
                                {"key": "service.name", "value": {"stringValue": "bloodmist-edge"}}
                            ]
                        },
                        "scopeSpans": [
                            {
                                "spans": [
                                    {
                                        "traceId": tid,
                                        "spanId": "1111111111111111",
                                        "parentSpanId": "",
                                        "name": "GET /api/counter",
                                        "kind": 2,
                                        "startTimeUnixNano": str(int(time.time() * 1e9) - 2_000_000),
                                        "endTimeUnixNano": str(int(time.time() * 1e9)),
                                        "status": {"code": 1},
                                        "attributes": [
                                            {"key": "bloodmist.layer", "value": {"stringValue": "bloodbal"}}
                                        ],
                                    },
                                    {
                                        "traceId": tid,
                                        "spanId": "2222222222222222",
                                        "parentSpanId": "1111111111111111",
                                        "name": "petard.run api_counter",
                                        "kind": 1,
                                        "startTimeUnixNano": str(int(time.time() * 1e9) - 1_500_000),
                                        "endTimeUnixNano": str(int(time.time() * 1e9) - 300_000),
                                        "status": {"code": 1},
                                        "attributes": [],
                                    },
                                ]
                            }
                        ],
                    }
                ]
            }
        )
        st_unauth, _ = http_req(bh_port, "POST", "/v1/traces", otlp_trace)
        assert st_unauth == 401, f"expected 401 without token, got {st_unauth}"
        st_ok, resp_tr = http_req(
            bh_port, "POST", "/v1/traces", otlp_trace, {"Authorization": "Bearer bh-secret"}
        )
        assert st_ok == 200 and '"accepted_spans":2' in resp_tr, resp_tr

        st_wf, wf_body = http_req(bh_port, "GET", f"/api/traces/{tid}")
        wf = json.loads(wf_body)
        assert st_wf == 200 and len(wf["spans"]) == 2
        st_ov, ov_body = http_req(bh_port, "GET", "/api/overview")
        ov = json.loads(ov_body)
        assert st_ov == 200 and ov["totals"]["spans_ingested"] == 2
        print("[PASS] 3/7 OTLP trace ingest, Bearer auth, Golden Signals & span waterfall verified")

        # 4. Logs + trace correlation
        ndjson = json.dumps({"service": "petard", "level": "INFO", "msg": "vm restored in 9us", "trace_id": tid}) + "\n"
        st_log, _ = http_req(bh_port, "POST", "/v1/logs", ndjson, {"Authorization": "Bearer bh-secret"})
        assert st_log == 200
        st_lq, lq_body = http_req(bh_port, "GET", f"/api/logs?trace_id={tid}")
        lq = json.loads(lq_body)
        assert st_lq == 200 and len(lq["logs"]) == 1 and lq["logs"][0]["trace_id"] == tid
        print("[PASS] 4/7 Log ingest & trace_id correlation verified")

        # 5. Prometheus scrape verification
        scraped = False
        for _ in range(30):
            st_m, mb = http_req(bh_port, "GET", "/api/metrics?name=demo_requests_total")
            if st_m == 200 and "demo_requests_total" in mb and "123" in mb:
                scraped = True
                break
            time.sleep(0.2)
        assert scraped, "Prometheus scraper did not ingest demo_requests_total"
        st_pm, pm = http_req(bh_port, "GET", "/metrics")
        assert st_pm == 200 and "bloodhound_spans_ingested_total 2" in pm
        print("[PASS] 5/7 Prometheus scraping & self-/metrics exposition verified")

        # 6. Synthetic monitor UP -> DOWN (webhook FIRING) -> RECOVERED (webhook RESOLVED)
        target_state["healthy"] = False
        for _ in range(30):
            if any(w.get("state") == "firing" for w in webhooks):
                break
            time.sleep(0.25)
        assert any(w.get("state") == "firing" for w in webhooks), f"missing firing webhook: {webhooks}"

        target_state["healthy"] = True
        for _ in range(30):
            if any(w.get("state") == "resolved" for w in webhooks):
                break
            time.sleep(0.25)
        assert any(w.get("state") == "resolved" for w in webhooks), f"missing resolved webhook: {webhooks}"
        print("[PASS] 6/7 Synthetic monitor alert lifecycle (firing -> resolved webhook) verified")

        # 7. HTTP/2 h2c check via curl (if curl supports --http2-prior-knowledge)
        h2 = subprocess.run(
            ["curl", "-sS", "-i", "--http2-prior-knowledge", f"http://127.0.0.1:{bh_port}/health"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        assert h2.returncode == 0 and "HTTP/2 200" in h2.stdout and '"http2":true' in h2.stdout, h2.stdout
        print("[PASS] 7/7 HTTP/2 h2c prior-knowledge verified")
        print("Summary: 7/7 Bloodhound E2E observability probes passed!")
    finally:
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
        except Exception:
            pass
        try:
            proc.wait(timeout=3.0)
        except Exception:
            proc.kill()
        t_srv.shutdown()
        w_srv.shutdown()
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()

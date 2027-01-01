#!/usr/bin/env python3
"""Ingest and trace-search benchmark for bloodhound (stdlib only).

Sends OTLP/HTTP JSON traces of 18 spans across 4 services (8 span + 5 resource attributes each)
to a server it starts on a free port, then times searches on the full database.

    python3 tools/bloodhound_bench.py ./target/bloodhound --spans 1000000
"""
import argparse
import http.client
import json
import os
import random
import shutil
import signal
import socket
import statistics
import subprocess
import tempfile
import time
from urllib.parse import quote

SERVICES = ["gateway", "orders", "billing", "worker"]
SPANS = 18


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def kv(k, v):
    return {"key": k, "value": {"stringValue": v}}


def trace_template():
    """One trace as JSON text with %-style holes that are cheap to fill."""
    rss = []
    for si, svc in enumerate(SERVICES):
        spans = []
        for i in range(si, SPANS, len(SERVICES)):
            spans.append({
                "traceId": "@TRACE@", "spanId": "@SPAN@%02x" % i,
                "parentSpanId": "" if i == 0 else "@SPAN@%02x" % ((i - 1) // 2),
                "name": f"{svc}.op{i}", "kind": 2, "startTimeUnixNano": "@TS@%06d" % (i * 1000),
                "endTimeUnixNano": "@TS@%06d" % (900000 - i * 1000),
                "status": {"code": "@ERR@" if i == 9 else 1},
                "attributes": [
                    kv("app.org.id", "@ORG@"), kv("app.workflow.id", "@WF@"), kv("app.request.id", "@SPAN@"),
                    kv("http.request.method", "POST"), kv("http.route", f"/v1/{svc}/{{id}}"),
                    {"key": "http.response.status_code", "value": {"intValue": "200"}},
                    kv("span.index", str(i)), kv("rpc.system", "grpc"),
                ],
            })
        rss.append({
            "resource": {"attributes": [
                kv("service.name", svc), kv("service.version", "1.4.2"), kv("deployment.environment.name", "dev"),
                kv("host.name", f"{svc}-0"), kv("telemetry.sdk.language", "go"),
            ]},
            "scopeSpans": [{"scope": {"name": "bench"}, "spans": spans}],
        })
    return json.dumps(rss)[1:-1].replace('"@ERR@"', "@ERR@")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("bin")
    ap.add_argument("--spans", type=int, default=1_000_000)
    ap.add_argument("--batch-traces", type=int, default=28, help="traces per request (28 = 504 spans)")
    ap.add_argument("--max-rows", type=int, default=0)
    ap.add_argument("--data", default="", help="keep the database in this directory")
    ap.add_argument("--no-search", action="store_true")
    a = ap.parse_args()

    data = a.data or tempfile.mkdtemp(prefix="bh_bench_")
    port = free_port()
    cmd = [a.bin, "server", "--listen", f"127.0.0.1:{port}", "--data", data]
    if a.max_rows:
        cmd += ["--max-rows", str(a.max_rows)]
    began = time.perf_counter()
    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, start_new_session=True)
    try:
        for _ in range(1200):
            try:
                socket.create_connection(("127.0.0.1", port), 0.5).close()
                break
            except OSError:
                time.sleep(0.05)
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=120)
        conn.request("GET", "/health")
        conn.getresponse().read()
        print(f"ready after {time.perf_counter() - began:.2f}s")
        tpl = trace_template()
        rnd = random.Random(7)
        traces = a.spans // SPANS
        t0_ms = int(time.time() * 1000) - 3_000_000
        last_wf = ""
        lat, sent, t = [], 0, 0
        while t < traces:
            parts = []
            for _ in range(min(a.batch_traces, traces - t)):
                last_wf = f"wf-{t}"
                parts.append(tpl.replace("@TRACE@", "%032x" % rnd.getrandbits(128))
                             .replace("@SPAN@", "%014x" % rnd.getrandbits(56))
                             .replace("@TS@", str(t0_ms + t * 3_000_000 // traces))
                             .replace("@ORG@", f"org-{t % 200}").replace("@WF@", last_wf)
                             .replace("@ERR@", "2" if t % 50 == 0 else "1"))
                t += 1
            body = ('{"resourceSpans":[' + ",".join(parts) + "]}").encode()
            s = time.perf_counter()
            conn.request("POST", "/v1/traces", body, {"Content-Type": "application/json"})
            r = conn.getresponse()
            n = json.loads(r.read())["accepted_spans"]
            lat.append(time.perf_counter() - s)
            sent += n
            if len(lat) % 400 == 0:
                print(f"  {sent:>9} spans, last 400 requests {400 * a.batch_traces * SPANS / sum(lat[-400:]):,.0f} spans/s", flush=True)
        print(f"ingest: {sent} spans in {sum(lat):.1f}s = {sent / sum(lat):,.0f} spans/s, "
              f"request p50 {statistics.median(lat) * 1000:.1f} ms, p99 {sorted(lat)[len(lat) * 99 // 100] * 1000:.0f} ms, max {max(lat) * 1000:.0f} ms")
        rss = subprocess.run(["ps", "-o", "rss=", "-p", str(proc.pid)], capture_output=True, text=True).stdout.strip()
        size = sum(os.path.getsize(os.path.join(data, f)) for f in os.listdir(data))
        print(f"server memory {int(rss) // 1024} MB, files {size / 1e6:,.0f} MB")
        if a.no_search:
            return
        now = int(time.time() * 1000)
        attr = lambda k, v: "attr=" + quote(f"{k}={v}", safe="")
        cases = {
            "recent, no filter": "",
            "service": "service=billing",
            "unique attribute": attr("app.workflow.id", last_wf),
            "absent value": attr("app.workflow.id", "nope"),
            "1/200 attribute": attr("app.org.id", "org-7"),
            "on every trace": attr("deployment.environment.name", "dev"),
            "attribute + service": attr("app.org.id", "org-7") + "&service=billing",
            "two attributes": attr("app.org.id", "org-7") + "&" + attr("app.workflow.id", "wf-7"),
            "attribute + errors": attr("app.org.id", "org-50") + "&status=error",
            "attribute + errors, no match": attr("app.org.id", "org-7") + "&status=error",
            "common + old 1 min range": attr("deployment.environment.name", "dev") + f"&since={t0_ms}&until={t0_ms + 60000}",
            "errors + 15 min range": f"status=error&since={now - 2_000_000}&until={now - 1_100_000}",
        }
        for name, q in cases.items():
            ms = []
            for _ in range(7):
                s = time.perf_counter()
                conn.request("GET", "/api/traces?" + q)
                out = json.loads(conn.getresponse().read())
                ms.append((time.perf_counter() - s) * 1000)
            print(f"  {name:<30} first {ms[0]:7.1f} ms  median {statistics.median(ms):7.1f} ms  {len(out['traces'])} traces")
        for path in ("/health", "/api/overview?window_ms=3600000", "/api/endpoints?window_ms=3600000", "/api/timeseries?window_ms=3600000", "/metrics"):
            s = time.perf_counter()
            conn.request("GET", path)
            conn.getresponse().read()
            print(f"  {path:<40} {(time.perf_counter() - s) * 1000:8.1f} ms")
    finally:
        os.killpg(proc.pid, signal.SIGTERM)
        proc.wait()
        if not a.data:
            shutil.rmtree(data, ignore_errors=True)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Live probe for trace search, span links, upgrades and hostile OTLP input (stdlib + curl only).

    python3 tools/bloodhound_trace_probe.py ./target/bloodhound

  1. Attributes, resource and links arrive the same way by OTLP/HTTP JSON, HTTP protobuf and gRPC
  2. Search by attribute combined with service, time range and errors only
  3. Bad search requests get 400, attribute text is never read as SQL
  4. `bloodhound query traces|trace|health`
  5. gzip bodies over HTTP and gRPC, wrong or broken encodings refused
  6. --redact: hidden values cannot be searched and are absent from links
  7. A database written by 0.1.7 opens, and its old spans can be searched
  8. Malformed OTLP, damaged at random, never ends the process
  9. SIGTERM ends the server cleanly and the database is intact
"""
import gzip
import http.client
import json
import os
import random
import shutil
import signal
import sqlite3
import struct
import subprocess
import sys
import tempfile
import time
from urllib.parse import quote

from bloodhound_probe import free_port, http_req, stop_proc, wait_ready

TOTAL = 11
EXPORT = "/opentelemetry.proto.collector.trace.v1.TraceService/Export"
NOW_MS = int(time.time() * 1000)
LINKED = "ab" * 16


def passed(n, text):
    print(f"[PASS] {n}/{TOTAL} {text}", flush=True)


# --- OTLP builders -----------------------------------------------------------------------------
def varint(v):
    out = bytearray()
    while v > 0x7F:
        out.append(v & 0x7F | 0x80)
        v >>= 7
    out.append(v)
    return bytes(out)


def pb(field, payload):
    return varint(field << 3 | 2) + varint(len(payload)) + payload


def pb_kv(k, v):
    return pb(1, k.encode()) + pb(2, pb(1, v.encode()))


def js_kv(k, v):
    return {"key": k, "value": {"stringValue": v}}


def js_trace(tid, service, attrs, resource=(), link_attrs=(), status=1, start_ms=NOW_MS):
    return {"resourceSpans": [{
        "resource": {"attributes": [js_kv("service.name", service)] + [js_kv(*a) for a in resource]},
        "scopeSpans": [{"spans": [{
            "traceId": tid, "spanId": tid[:16], "name": f"{service}.op", "kind": 2,
            "startTimeUnixNano": str(start_ms * 1_000_000), "endTimeUnixNano": str(start_ms * 1_000_000 + 5_000_000),
            "status": {"code": status}, "attributes": [js_kv(*a) for a in attrs],
            "links": [{"traceId": LINKED, "spanId": "cd" * 8, "attributes": [js_kv(*a) for a in link_attrs]}],
        }]}]}]}


def pb_trace(tid, service, attrs, resource=(), link_attrs=(), status=1, start_ms=NOW_MS):
    ns = start_ms * 1_000_000
    link = pb(1, bytes.fromhex(LINKED)) + pb(2, b"\xcd" * 8) + b"".join(pb(4, pb_kv(*a)) for a in link_attrs)
    span = (pb(1, bytes.fromhex(tid)) + pb(2, bytes.fromhex(tid[:16])) + pb(5, f"{service}.op".encode())
            + varint(6 << 3) + varint(2)
            + varint(7 << 3 | 1) + struct.pack("<Q", ns) + varint(8 << 3 | 1) + struct.pack("<Q", ns + 5_000_000)
            + b"".join(pb(9, pb_kv(*a)) for a in attrs) + pb(13, link)
            + pb(15, varint(3 << 3) + varint(status)))
    res = pb(1, pb_kv("service.name", service)) + b"".join(pb(1, pb_kv(*a)) for a in resource)
    return pb(1, pb(1, res) + pb(2, pb(2, span)))


# --- transport ---------------------------------------------------------------------------------
def post(port, body, ctype="application/json", path="/v1/traces", **headers):
    hdrs = {"Content-Type": ctype, **{k.replace("_", "-"): v for k, v in headers.items()}}
    return http_req(port, "POST", path, body, hdrs)


def grpc(port, tmp, body, compressed=0):
    frame = os.path.join(tmp, "frame.bin")
    with open(frame, "wb") as f:
        f.write(bytes([compressed]) + struct.pack(">I", len(body)) + body)
    cmd = ["curl", "-sS", "-v", "--max-time", "5", "--http2-prior-knowledge", "-X", "POST",
           "-H", "Content-Type: application/grpc", "-H", "TE: trailers", "--data-binary", f"@{frame}", "-o", os.devnull]
    if compressed:
        cmd += ["-H", "grpc-encoding: gzip"]
    err = subprocess.run(cmd + [f"http://127.0.0.1:{port}{EXPORT}"], capture_output=True, text=True).stderr.lower()
    return next((line.split("grpc-status:")[1].strip() for line in err.splitlines() if "grpc-status:" in line), None)


def search(port, *attrs, **params):
    q = [f"attr={quote(a, safe='')}" for a in attrs] + [f"{k}={quote(str(v), safe='')}" for k, v in params.items()]
    st, body = http_req(port, "GET", "/api/traces?" + "&".join(q))
    assert st == 200, (attrs, params, st, body)
    return {t["trace_id"] for t in json.loads(body)["traces"]}


def detail(port, tid):
    st, body = http_req(port, "GET", f"/api/traces/{tid}")
    assert st == 200, (tid, st, body)
    return json.loads(body)["spans"]


def main():
    binary = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else "./target/bloodhound")
    tmp = tempfile.mkdtemp(prefix="bh_trace_probe_")
    procs = []

    def start(data, *extra):
        port, rpc = free_port(), free_port()
        log = open(os.path.join(tmp, f"{port}.log"), "wb")
        proc = subprocess.Popen([binary, "server", "--listen", f"127.0.0.1:{port}", "--grpc-listen", f"127.0.0.1:{rpc}",
                                 "--data", data, *extra], stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
        procs.append(proc)
        assert wait_ready(port), open(log.name).read()
        return proc, port, rpc

    def cli(port, *args):
        return subprocess.run([binary, "query", *args, "--target", f"127.0.0.1:{port}"],
                              capture_output=True, text=True, timeout=10)

    try:
        data = os.path.join(tmp, "data")
        proc, port, rpc = start(data)

        ids = {"json": "a1" * 16, "pb": "a2" * 16, "grpc": "a3" * 16}
        common = dict(resource=[("host.name", "h-1")], link_attrs=[("why", "retry")])
        attrs = {k: [("app.org.id", "org_1"), ("via", k)] for k in ids}
        assert post(port, json.dumps(js_trace(ids["json"], "web", attrs["json"], **common)))[0] == 200
        assert post(port, pb_trace(ids["pb"], "api", attrs["pb"], status=2, **common), "application/x-protobuf")[0] == 200
        assert grpc(rpc, tmp, pb_trace(ids["grpc"], "web", attrs["grpc"], start_ms=NOW_MS - 3_600_000, **common)) == "0"
        for kind, tid in ids.items():
            (span,) = detail(port, tid)
            assert span["attributes"]["via"] == kind and span["resource"]["host.name"] == "h-1", span
            (link,) = span["links"]
            assert link["trace_id"] == LINKED and link["span_id"] == "cd" * 8 and link["attributes"] == {"why": "retry"}, link
        passed(1, "attributes, resource and links stored alike from JSON, HTTP protobuf and gRPC")

        everything = set(ids.values())
        assert search(port, "app.org.id=org_1") == everything
        assert search(port, "host.name=h-1") == everything, "resource attribute"
        assert search(port, "app.org.id=org_1", "via=pb") == {ids["pb"]}
        assert search(port, "app.org.id=org_1", service="web") == {ids["json"], ids["grpc"]}
        assert search(port, "app.org.id=org_1", status="error") == {ids["pb"]}
        assert search(port, "app.org.id=org_1", since=NOW_MS - 60_000) == {ids["json"], ids["pb"]}
        assert search(port, "app.org.id=org_1", until=NOW_MS - 60_000) == {ids["grpc"]}
        assert search(port, "app.org.id=org_1", "via=pb", service="web") == set()
        assert search(port, "app.org.id=org_") == set() and search(port, "app.org.i=dorg_1") == set(), "exact match only"
        assert len(search(port, "app.org.id=org_1", limit=1)) == 1
        passed(2, "search by attribute with service, time range, errors only and limit")

        for bad in ["attr=", "attr=novalue", "attr=%3Dx", "attr=%zz", "since=abc", "until=-",
                    "since=99999999999999999999999", "&".join(["attr=a%3Db"] * 17)]:
            st, body = http_req(port, "GET", "/api/traces?" + bad)
            assert st == 400, (bad, st, body)
        for text in ["x=' OR 1=1 --", "'; DROP TABLE spans; --=1", "a=\x00\x01\u2028\U0001f480", "k=" + "v" * 4000]:
            assert search(port, text) == set()
        assert search(port, service="' OR '1'='1") == set()
        assert search(port, "app.org.id=org_1") == everything
        passed(3, "bad search requests get 400, attribute text is never read as SQL")

        out = cli(port, "traces", "--attr", "app.org.id=org_1", "--errors", "--since", "15m")
        assert out.returncode == 0 and ids["pb"] in out.stdout and ids["json"] not in out.stdout, out
        out = cli(port, "trace", ids["grpc"])
        assert out.returncode == 0 and LINKED in out.stdout, out
        assert cli(port, "health").returncode == 0 and cli(free_port(), "health").returncode != 0
        assert cli(port, "traces", "--attrr", "a=b").returncode != 0, "a mistyped option must not be ignored"
        passed(4, "query traces, trace and health on the command line")

        z = "b1" * 16
        body = json.dumps(js_trace(z, "web", [("gz", "http")])).encode()
        assert post(port, gzip.compress(body), Content_Encoding="gzip")[0] == 200
        assert grpc(rpc, tmp, gzip.compress(pb_trace("b2" * 16, "web", [("gz", "grpc")])), compressed=1) == "0"
        assert search(port, "gz=http") == {z} and search(port, "gz=grpc") == {"b2" * 16}
        assert post(port, gzip.compress(body)[:-9], Content_Encoding="gzip")[0] == 400
        assert post(port, body, Content_Encoding="br")[0] == 415
        assert post(port, gzip.compress(b"\0" * (64 << 20)), Content_Encoding="gzip")[0] in (400, 413), "gzip bomb"
        passed(5, "gzip bodies accepted over HTTP and gRPC, broken, oversized and unknown encodings refused")

        _, red, red_rpc = start(os.path.join(tmp, "redacted"), "--redact", "--readonly-ui", "--ingest-token", "tok")
        secret = [("authorization", "Bearer s3cret"), ("peer", "10.1.2.3:8080"), ("app.org.id", "org_9")]
        st, _ = post(red, json.dumps(js_trace("c1" * 16, "web", secret, resource=secret[:2], link_attrs=secret)),
                     Authorization="Bearer tok")
        assert st == 200, st
        assert search(red, "app.org.id=org_9") == {"c1" * 16}
        for hidden in ["authorization=Bearer s3cret", "authorization=wrong", "peer=10.1.2.3:8080", "peer=10.9.9.9:1"]:
            st, body = http_req(red, "GET", "/api/traces?attr=" + quote(hidden, safe=""))
            assert st == 400 and "c1c1" not in body, (hidden, st, body)
        text = json.dumps(detail(red, "c1" * 16))
        assert "s3cret" not in text and "10.1.2.3" not in text and LINKED in text and "org_9" in text, text
        passed(6, "--redact: hidden values cannot be searched, right or wrong, and are absent from links and resource")

        old = os.path.join(tmp, "old")
        os.makedirs(old)
        old_db(os.path.join(old, "bloodhound.sqlite"))
        _, up, _ = start(old)
        assert search(up, "app.org.id=o7") == {"%032x" % i for i in range(7, 3000, 1000)}
        assert search(up, "app.org.id=o7", status="error") == {"%032x" % 7}
        (span,) = detail(up, "%032x" % 7)
        assert span["links"] == [] and span["attributes"] == {"app.org.id": "o7"}, span
        assert post(up, json.dumps(js_trace("c2" * 16, "web", [("app.org.id", "o7")])))[0] == 200
        assert "c2" * 16 in search(up, "app.org.id=o7")
        passed(7, "a 0.1.7 database opens and its spans can be searched")

        rng = random.Random(7)
        good_js = json.dumps(js_trace("d1" * 16, "web", [("a", "b\u00e9")], **common)).encode()
        good_pb = pb_trace("d2" * 16, "web", [("a", "b")], **common)
        fixed = [b"", b"{", b"[" * 100_000, b'{"resourceSpans":' * 5000, b"\xff" * 1000, b"\x0a\xff\xff\xff\xff\xff\xff\xff\xff\xff\x01",
                 b'{"resourceSpans":[{"scopeSpans":[{"spans":[{"links":[{"traceId":5,"attributes":[null,{"key":{}}]},3,null]}]}]}]}',
                 good_js.replace(str(NOW_MS * 1_000_000).encode(), b"-9223372036854775808"),
                 good_js.replace(str(NOW_MS * 1_000_000).encode(), b"1e400"),
                 good_js.replace(b'"links": [', b'"links": [' + b'{"traceId":"x"},' * 20_000)]
        bodies = [(b, t) for b in fixed for t in ("application/json", "application/x-protobuf")]
        for good, ctype in ((good_js, "application/json"), (good_pb, "application/x-protobuf")):
            for _ in range(1000):
                b = bytearray(good)
                for _ in range(rng.randint(1, 4)):
                    b[rng.randrange(len(b))] = rng.choice([0, 0x7F, 0x80, 0xFF, 0x22, 0x5C, 0x7B, rng.randrange(256)])
                bodies.append((bytes(b[:rng.randint(1, len(b))] if rng.random() < 0.3 else b), ctype))
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        for body, ctype in bodies:
            conn.request("POST", "/v1/traces", body=body, headers={"Content-Type": ctype})
            resp = conn.getresponse()
            resp.read()
            assert resp.status in (200, 400), (resp.status, ctype, body[:200])
            assert proc.poll() is None, (ctype, body[:400])
        conn.close()
        for body in (b"", b"\xff" * 50, good_pb[:-3], b"\x1f\x8b\x08" + b"\0" * 20):
            for flag in (0, 1, 7):
                grpc(rpc, tmp, body, flag)
        st, body = http_req(port, "GET", "/api/traces?limit=200")
        assert st == 200 and proc.poll() is None
        for t in json.loads(body)["traces"]:
            http_req(port, "GET", "/api/traces/" + quote(t["trace_id"], safe=""))
        assert proc.poll() is None and search(port, "app.org.id=org_1") == everything
        passed(8, f"{len(bodies)} malformed OTLP bodies, the process is still serving")

        proc.send_signal(signal.SIGTERM)
        assert proc.wait(10) == 0, proc.returncode
        db = sqlite3.connect(os.path.join(data, "bloodhound.sqlite"))
        assert db.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        db.close()
        _, again, _ = start(data)
        assert search(again, "app.org.id=org_1") == everything
        passed(9, "SIGTERM ends the server cleanly, the database is intact and searchable after a restart")

        for path, pick in (("/health", lambda d: d), ("/api/overview", lambda d: d["totals"])):
            now = pick(json.loads(http_req(again, "GET", path)[1]))
            db = sqlite3.connect(f"file:{data}/bloodhound.sqlite?mode=ro", uri=True)
            rows = {k: db.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for k, t in
                    (("spans", "spans"), ("metrics", "metrics"), ("logs", "logs"), ("alerts", "alert_events"))}
            db.close()
            assert rows["spans"] > 0 and {k: now.get(k + "_stored") for k in rows} == rows, (path, now, rows)
        passed(10, "after a restart /health and /api/overview count what is stored")

        never = os.path.join(tmp, "never")
        for cmd in (["server", "--listen", "0.0.0.0:0", "--data", never, "--help"], ["server", "-h"], ["restore", "--help"]):
            r = subprocess.run([binary, *cmd], capture_output=True, text=True, timeout=5)
            assert r.returncode == 0 and "Usage:" in r.stdout and "--max-rows" in r.stdout, (cmd, r)
        assert not os.path.exists(never)
        passed(11, "--help after other options prints the help and starts nothing")
        print(f"Summary: {TOTAL}/{TOTAL} trace search and link probes passed!")
    finally:
        for p in procs:
            stop_proc(p)
        shutil.rmtree(tmp, ignore_errors=True)


def old_db(path):
    """3000 one-span traces in the schema of 0.1.7, written by the reference SQLite."""
    db = sqlite3.connect(path)
    db.execute("PRAGMA journal_mode=WAL")
    db.executescript("""
        CREATE TABLE spans (id INTEGER PRIMARY KEY AUTOINCREMENT, ts_ms INTEGER NOT NULL, trace_id TEXT NOT NULL, span_id TEXT NOT NULL, parent_span_id TEXT NOT NULL, service TEXT NOT NULL, name TEXT NOT NULL, kind INTEGER NOT NULL, start_ns INTEGER NOT NULL, end_ns INTEGER NOT NULL, duration_us INTEGER NOT NULL, status_code INTEGER NOT NULL, status_msg TEXT NOT NULL, attrs_json TEXT NOT NULL);
        CREATE INDEX idx_spans_trace ON spans (trace_id, start_ns);
        CREATE INDEX idx_spans_ts ON spans (ts_ms DESC);
        CREATE INDEX idx_spans_svc ON spans (service, ts_ms DESC);
    """)
    db.executemany(
        "INSERT INTO spans (ts_ms, trace_id, span_id, parent_span_id, service, name, kind, start_ns, end_ns, duration_us, status_code, status_msg, attrs_json)"
        " VALUES (?, ?, ?, '', 'web', 'old.op', 2, ?, ?, 1000, ?, '', ?)",
        [(NOW_MS, "%032x" % i, "%016x" % i, NOW_MS * 1_000_000, NOW_MS * 1_000_000 + 1_000_000, 2 if i == 7 else 1,
          json.dumps({"app.org.id": f"o{i % 1000}"})) for i in range(3000)])
    db.commit()
    db.close()


if __name__ == "__main__":
    main()

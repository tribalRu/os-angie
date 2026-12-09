#!/usr/bin/env python3
"""CI smoke test with the real Angie: routing by Host, failover, routes, headers, port conflicts.

usage: ci_smoke.py [--render-only] [path to angie]
"""
import http.client
import http.server
import os
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src", "opnsense", "scripts", "OPNsense", "Angie"))
from angie_lib import render  # noqa: E402

LISTEN_PORT, DEAD_PORT, A_PORT, B_PORT, BUSY_PORT = 18080, 18099, 18091, 18092, 18095
WEB, API = "aaaaaaaa-0000-4000-8000-000000000001", "aaaaaaaa-0000-4000-8000-000000000002"
HTTP = {"worker_processes": "1", "worker_connections": 256, "keepalive_timeout": "65",
        "client_max_body_size": "1m", "server_tokens": False, "gzip": False, "extra": ""}


def backend(host, port, **kw):
    d = {"host": host, "port": port, "weight": 1, "max_fails": 1, "fail_timeout": "10s", "backup": False, "down": False}
    d.update(kw)
    return d


def route(uuid, **kw):
    d = {"uuid": uuid, "enabled": True, "match": "prefix", "path": "/", "action": "proxy", "target": "",
         "target_site": "", "websocket": False, "host_header": "client", "custom_host": "", "read_timeout": "10s",
         "send_timeout": "10s", "buffering": True, "client_max_body_size": "", "extra": ""}
    d.update(kw)
    return d


def site(uuid, name, hosts, listen, backends, routes=(), headers=()):
    return {"uuid": uuid, "enabled": True, "name": name, "hostnames": hosts, "listen": listen,
            "default_server": False, "algorithm": "round_robin", "keepalive": 0, "extra": "",
            "backends": backends, "routes": list(routes), "headers": list(headers)}


def two_site_config(listen_port=LISTEN_PORT):
    listen = [f"127.0.0.1:{listen_port}"]
    web = site(WEB, "web", ["web.test"], listen,
               [backend("127.0.0.1", DEAD_PORT), backend("127.0.0.1", A_PORT)],
               routes=[route("cccccccc-0000-4000-8000-000000000001", path="/api/", target_site=API),
                       route("cccccccc-0000-4000-8000-000000000002", match="exact", path="/healthz",
                             action="return", target="200 ok"),
                       route("cccccccc-0000-4000-8000-000000000003", path="/old/", action="redirect",
                             target="https://example.com/new/")],
               headers=[{"route": "", "direction": "response", "name": "X-Frame-Options", "value": "DENY"}])
    api = site(API, "api", ["api.test"], listen, [backend("127.0.0.1", B_PORT)])
    return {"enabled": True, "http": dict(HTTP), "sites": [web, api], "modules": []}


class Backend(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        body = f"{self.server.label}:{self.path}:{self.headers.get('Host', '')}".encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def serve(label, port):
    server = http.server.ThreadingHTTPServer(("127.0.0.1", port), Backend)
    server.label = label
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def get(port, host, path):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    conn.putrequest("GET", path, skip_host=True)
    conn.putheader("Host", host)
    conn.endheaders()
    resp = conn.getresponse()
    body = resp.read().decode()
    headers = {k.lower(): v for k, v in resp.getheaders()}
    conn.close()
    return resp.status, body, headers


def wait_port(port, up=True, seconds=8):
    end = time.time() + seconds
    while time.time() < end:
        try:
            http.client.HTTPConnection("127.0.0.1", port, timeout=1).connect()
            if up:
                return True
        except OSError:
            if not up:
                return True
        time.sleep(0.2)
    return False


def main():
    render_only = "--render-only" in sys.argv
    angie = next((a for a in sys.argv[1:] if not a.startswith("--")), "angie")
    work = tempfile.mkdtemp(prefix="smoke-")
    paths = render.Paths(pid=f"{work}/angie.pid", error_log=f"{work}/error.log", access_log=f"{work}/access.log",
                         mime_types="/usr/local/etc/angie/mime.types", modules_dir=work)
    conf = f"{work}/os-angie.conf"
    open(conf, "w", encoding="utf-8").write(render.render(two_site_config(), paths, []))
    if render_only:
        print(open(conf, encoding="utf-8").read())
        return 0

    failures = []

    def check(name, ok, detail=""):
        print(("OK   " if ok else "FAIL ") + name + ("" if ok else f": {detail}"))
        if not ok:
            failures.append(name)

    serve("A", A_PORT)
    serve("B", B_PORT)

    res = subprocess.run([angie, "-t", "-c", conf], capture_output=True, text=True)
    check("angie -t accepts the generated two-site config", res.returncode == 0, res.stderr)
    bad = f"{work}/bad.conf"
    open(bad, "w").write("worker_processes 1;\nbogus_directive on;\nevents {}\n")
    check("angie -t rejects an invalid config", subprocess.run([angie, "-t", "-c", bad], capture_output=True).returncode != 0)

    start = subprocess.run([angie, "-c", conf], capture_output=True, text=True)
    check("start on a free port", start.returncode == 0 and wait_port(LISTEN_PORT), start.stderr)
    try:
        for i in range(6):  # failover: one of the two web backends is dead
            status, body, headers = get(LISTEN_PORT, "web.test", "/")
            if status != 200 or not body.startswith("A:"):
                check("failover to the live backend", False, f"request {i}: {status} {body}")
                break
        else:
            check("failover to the live backend", True)
        status, body, headers = get(LISTEN_PORT, "api.test", "/")
        check("Host api.test goes to the api site", status == 200 and body.startswith("B:"), f"{status} {body}")
        status, body, headers = get(LISTEN_PORT, "web.test", "/api/x")
        check("/api/ on web is proxied to the api site's backends",
              status == 200 and body.startswith("B:/api/x:web.test"), f"{status} {body}")
        status, body, headers = get(LISTEN_PORT, "web.test", "/healthz")
        check("exact route returns the fixed answer", status == 200 and body == "ok", f"{status} {body}")
        status, body, headers = get(LISTEN_PORT, "web.test", "/old/")
        check("redirect route", status == 301 and headers.get("location") == "https://example.com/new/", f"{status} {headers}")
        check("site-level response header is present on proxied and returned answers",
              get(LISTEN_PORT, "web.test", "/")[2].get("x-frame-options") == "DENY"
              and get(LISTEN_PORT, "web.test", "/healthz")[2].get("x-frame-options") == "DENY")
        status, body, headers = get(LISTEN_PORT, "other.test", "/")
        check("unknown Host is answered by the first site on the address", status == 200, f"{status} {body}")
    finally:
        stop = subprocess.run([angie, "-c", conf, "-s", "stop"], capture_output=True, text=True)
        check("stop", stop.returncode == 0 and wait_port(LISTEN_PORT, up=False), stop.stderr)

    busy = http.server.ThreadingHTTPServer(("127.0.0.1", BUSY_PORT), Backend)
    busy.label = "busy"
    threading.Thread(target=busy.serve_forever, daemon=True).start()
    conf2 = f"{work}/busy.conf"
    paths2 = render.Paths(pid=f"{work}/busy.pid", error_log=f"{work}/error2.log", access_log=f"{work}/access2.log",
                          mime_types="/usr/local/etc/angie/mime.types", modules_dir=work)
    open(conf2, "w", encoding="utf-8").write(render.render(two_site_config(BUSY_PORT), paths2, []))
    res = subprocess.run([angie, "-c", conf2], capture_output=True, text=True)
    check("start on an OCCUPIED port fails (non-zero)", res.returncode != 0, "angie started although the port is held")
    print(f"smoke: {'FAILED: ' + ', '.join(failures) if failures else 'all checks passed'}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())

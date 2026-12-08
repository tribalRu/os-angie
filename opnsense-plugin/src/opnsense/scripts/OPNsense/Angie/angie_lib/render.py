"""Render the loaded configuration (loader.load_config) into one Angie configuration file.

Every user supplied value goes through angie_lib.serialize (fails closed); free-form extras go
through angie_lib.guard. User text never becomes an identifier: upstream names derive from
the (validated) site UUID.
"""

import re
from dataclasses import dataclass

from . import guard
from . import modules as modules_lib
from . import serialize as S
from .serialize import UnsafeValue

_UUID_RE = re.compile(r"^[0-9A-Fa-f]{8}(?:-[0-9A-Fa-f]{4}){3}-[0-9A-Fa-f]{12}$")
_WORKERS_RE = re.compile(r"^(?:auto|[1-9]\d{0,2})$")
_ALGORITHMS = {"round_robin": None, "least_conn": "least_conn", "ip_hash": "ip_hash"}
_INDENT = "    "


@dataclass(frozen=True)
class Paths:
    pid: str = "/var/run/os-angie.pid"
    error_log: str = "/var/log/angie/os-angie-error.log"
    access_log: str = "/var/log/angie/os-angie-access.log"
    mime_types: str = "/usr/local/etc/angie/mime.types"
    modules_dir: str = modules_lib.MODULES_DIR


def _uuid(value):
    if not isinstance(value, str) or not _UUID_RE.match(value):
        raise UnsafeValue(f"invalid uuid: {value!r}")
    return value


def _upstream_name(uuid):
    return "s_" + _uuid(uuid).replace("-", "_")


def _bounded_int(value, what, low, high):
    if isinstance(value, bool):
        raise UnsafeValue(f"invalid {what}")
    if isinstance(value, str) and value.isascii() and value.isdigit():
        value = int(value)
    if not isinstance(value, int) or not low <= value <= high:
        raise UnsafeValue(f"invalid {what}: {value!r}")
    return value


def _extra_lines(text, context, indent):
    errors = guard.check_extra(text or "", context)
    if errors:
        raise UnsafeValue(f"{context} extra directives rejected: " + "; ".join(errors))
    return [indent + line.strip() for line in (text or "").splitlines() if line.strip()]


def _usable(site):
    return [b for b in site["backends"] if not b["down"]]


def _upstream_lines(site):
    algorithm = site["algorithm"]
    if algorithm not in _ALGORITHMS:
        raise UnsafeValue(f"site {site['name']}: invalid algorithm {algorithm!r}")
    lines = [f"upstream {_upstream_name(site['uuid'])} {{"]
    if _ALGORITHMS[algorithm]:
        lines.append(f"{_INDENT}{_ALGORITHMS[algorithm]};")
    for b in site["backends"]:
        parts = [f"server {S.url_host(b['host'])}:{S.port(b['port'])}"]
        weight = _bounded_int(b["weight"], "weight", 0, 1000)
        max_fails = _bounded_int(b["max_fails"], "max_fails", 0, 1000)
        if weight != 1:
            parts.append(f"weight={weight}")
        if max_fails != 1:
            parts.append(f"max_fails={max_fails}")
        if b["fail_timeout"] != "10s":
            parts.append(f"fail_timeout={S.seconds(b['fail_timeout'])}")
        if b["backup"]:
            parts.append("backup")
        if b["down"]:
            parts.append("down")
        lines.append(_INDENT + " ".join(parts) + ";")
    keepalive = _bounded_int(site["keepalive"], "keepalive", 0, 10000)
    if keepalive:
        lines.append(f"{_INDENT}keepalive {keepalive};")
    lines.append("}")
    return lines


def _location_header(route):
    match, path = route["match"], route["path"]
    value = S.location_path(path, match)
    prefix = {"prefix": "", "exact": "= ", "regex": "~ ", "regex_nocase": "~* "}[match]
    return f"location {prefix}{value} {{"


def _header_lines(headers, route_uuid, action, overrides=None):
    """add_header / proxy_set_header lines. Request headers named like a built-in proxy header
    are stored in `overrides` (they replace the built-in instead of duplicating it)."""
    lines = []
    for h in headers:
        if h["route"] not in ("", route_uuid):
            continue
        name = S.header_name(h["name"])
        value = S.quoted(h["value"], allow_vars=True)
        if h["direction"] == "request":
            if action != "proxy":
                continue
            if overrides is not None and name.lower() in overrides:
                overrides[name.lower()] = value
            else:
                lines.append(f"proxy_set_header {name} {value};")
        elif h["direction"] == "response":
            lines.append(f"add_header {name} {value} always;")
        else:
            raise UnsafeValue(f"invalid header direction: {h['direction']!r}")
    return lines


def _proxy_pass(site, route, sites_by_uuid):
    if route["target"]:
        return S.proxy_target(route["target"])
    if route["target_site"]:
        other = sites_by_uuid.get(route["target_site"])
        if other is None or not other["enabled"] or not _usable(other):
            raise UnsafeValue(
                f"site {site['name']}: route {route['path']}: target site not found, disabled or without usable backend")
        return "http://" + _upstream_name(other["uuid"])
    if not _usable(site):
        raise UnsafeValue(f"site {site['name']}: no usable backend")
    return "http://" + _upstream_name(site["uuid"])


def _location(site, route, sites_by_uuid):
    action = route["action"]
    body = []
    if action == "proxy":
        body.append(f"proxy_pass {_proxy_pass(site, route, sites_by_uuid)};")
        body.append("proxy_http_version 1.1;")
        mode = route["host_header"]
        if mode == "client":
            host = "$host"
        elif mode == "backend":
            host = "$proxy_host"
        elif mode == "custom":
            host = S.quoted(route["custom_host"])
        else:
            raise UnsafeValue(f"invalid host header mode: {mode!r}")
        builtin = [
            ("Host", host),
            ("X-Real-IP", "$remote_addr"),
            ("X-Forwarded-For", "$proxy_add_x_forwarded_for"),
            ("X-Forwarded-Proto", "$scheme"),
        ]
        if route["websocket"]:
            builtin += [("Upgrade", "$http_upgrade"), ("Connection", '"upgrade"')]
        else:
            builtin.append(("Connection", '""'))
        overrides = {name.lower(): None for name, _ in builtin}
        extra_headers = _header_lines(site["headers"], route["uuid"], action, overrides)
        for name, value in builtin:
            body.append(f"proxy_set_header {name} {overrides[name.lower()] or value};")
        body.append(f"proxy_read_timeout {S.seconds(route['read_timeout'])};")
        body.append(f"proxy_send_timeout {S.seconds(route['send_timeout'])};")
        if not route["buffering"]:
            body.append("proxy_buffering off;")
        if route["client_max_body_size"]:
            body.append(f"client_max_body_size {S.size(route['client_max_body_size'])};")
    elif action == "redirect":
        if not route["target"]:
            raise UnsafeValue(f"site {site['name']}: route {route['path']}: redirect target is required")
        body.append(f"return 301 {S.quoted(route['target'], allow_vars=True)};")
    elif action == "return":
        code_text, _, text = route["target"].partition(" ")
        code = S.status_code(code_text)
        body.append(f"return {code} {S.quoted(text, allow_vars=True)};" if text else f"return {code};")
    elif action == "static":
        root = route["target"]
        if not root.startswith("/"):
            raise UnsafeValue(f"site {site['name']}: route {route['path']}: static root must be an absolute path")
        body += [f"root {S.token(root)};", "try_files $uri $uri/ =404;"]
    else:
        raise UnsafeValue(f"invalid route action: {action!r}")
    if action != "proxy":
        extra_headers = _header_lines(site["headers"], route["uuid"], action)
    body += extra_headers
    body += _extra_lines(route["extra"], "route", "")
    return [_location_header(route)] + [_INDENT + line for line in body] + ["}"]


def _default_route():
    return {"uuid": "", "enabled": True, "match": "prefix", "path": "/", "action": "proxy", "target": "",
            "target_site": "", "websocket": False, "host_header": "client", "custom_host": "",
            "read_timeout": "60s", "send_timeout": "60s", "buffering": True, "client_max_body_size": "", "extra": ""}


def _server_lines(site, sites_by_uuid):
    if not site["listen"]:
        raise UnsafeValue(f"site {site['name']}: at least one listen address is required")
    suffix = " default_server" if site["default_server"] else ""
    lines = [f"listen {S.listen(entry)}{suffix};" for entry in site["listen"]]
    names = [S.hostname(h) for h in site["hostnames"]] or ["_"]
    lines.append(f"server_name {' '.join(names)};")
    lines += _extra_lines(site["extra"], "site", "")
    routes = [r for r in site["routes"] if r["enabled"]]
    if not any(r["match"] == "prefix" and r["path"] == "/" for r in routes):
        routes.append(_default_route())
    for route in routes:
        lines.append("")
        lines += _location(site, route, sites_by_uuid)
    return ["server {"] + [(_INDENT + line) if line else "" for line in lines] + ["}"]


def render(cfg, paths=Paths(), available_modules=None):
    http = cfg["http"]
    if available_modules is None:
        available_modules = modules_lib.discover(paths.modules_dir)
    workers = http["worker_processes"]
    if not isinstance(workers, str) or not _WORKERS_RE.match(workers):
        raise UnsafeValue(f"invalid worker_processes: {workers!r}")
    out = [
        "# Managed by os-angie. Changes are overwritten on Apply.",
        f"worker_processes {workers};",
        f"pid {paths.pid};",
        f"error_log {paths.error_log} warn;",
    ]
    out += modules_lib.load_directives(cfg["modules"], available_modules)
    out += [
        "",
        "events {",
        f"{_INDENT}worker_connections {_bounded_int(http['worker_connections'], 'worker_connections', 1, 100000)};",
        "}",
        "",
        "http {",
        f"{_INDENT}include {paths.mime_types};",
        f"{_INDENT}default_type application/octet-stream;",
        f"{_INDENT}access_log {paths.access_log};",
        f"{_INDENT}sendfile on;",
        f"{_INDENT}keepalive_timeout {S.seconds(http['keepalive_timeout'])};",
        f"{_INDENT}client_max_body_size {S.size(http['client_max_body_size'])};",
        f"{_INDENT}server_tokens {'on' if http['server_tokens'] else 'off'};",
        f"{_INDENT}gzip {'on' if http['gzip'] else 'off'};",
    ]
    if http["gzip"]:
        out.append(f"{_INDENT}gzip_types text/plain text/css application/json application/javascript "
                   "text/xml application/xml image/svg+xml;")
    out += _extra_lines(http["extra"], "http", _INDENT)
    sites = [s for s in cfg["sites"] if s["enabled"]]
    sites_by_uuid = {s["uuid"]: s for s in sites}
    for site in sites:
        _uuid(site["uuid"])
        block = []
        if _usable(site):
            block += _upstream_lines(site) + [""]
        block += _server_lines(site, sites_by_uuid)
        out.append("")
        out += [(_INDENT + line) if line else "" for line in block]
    out.append("}")
    return "\n".join(out) + "\n"

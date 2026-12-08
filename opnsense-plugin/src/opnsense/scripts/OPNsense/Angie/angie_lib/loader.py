"""Load the plugin settings from config.xml into plain dicts (see docs plan, Task 3)."""

import os
import xml.etree.ElementTree as ET

HTTP_DEFAULTS = {
    "worker_processes": "auto",
    "worker_connections": 1024,
    "keepalive_timeout": "65",
    "client_max_body_size": "1m",
    "server_tokens": False,
    "gzip": False,
    "extra": "",
}


def _text(node, name, default=""):
    child = node.find(name) if node is not None else None
    if child is None or child.text is None or child.text.strip() == "":
        return default
    return child.text.strip()


def _raw(node, name, default=""):
    """Text without stripping (free-form extras keep their formatting)."""
    child = node.find(name) if node is not None else None
    return default if child is None or child.text is None else child.text


def _bool(node, name, default=False):
    value = _text(node, name, None)
    if value is None:
        return default
    return value in ("1", "true", "yes")


def _int(node, name, default):
    value = _text(node, name, None)
    if value is None:
        return default
    try:
        return int(value)
    except ValueError:
        return value  # left as-is: the serializer rejects it later with a clear error


def _csv(node, name):
    return [item.strip() for item in _text(node, name, "").split(",") if item.strip()]


def _children(container, tag):
    return list(container.findall(tag)) if container is not None else []


def _load_http(angie):
    http = angie.find("http") if angie is not None else None
    return {
        "worker_processes": _text(http, "worker_processes", HTTP_DEFAULTS["worker_processes"]),
        "worker_connections": _int(http, "worker_connections", HTTP_DEFAULTS["worker_connections"]),
        "keepalive_timeout": _text(http, "keepalive_timeout", HTTP_DEFAULTS["keepalive_timeout"]),
        "client_max_body_size": _text(http, "client_max_body_size", HTTP_DEFAULTS["client_max_body_size"]),
        "server_tokens": _bool(http, "server_tokens", HTTP_DEFAULTS["server_tokens"]),
        "gzip": _bool(http, "gzip", HTTP_DEFAULTS["gzip"]),
        "extra": _raw(http, "extra", HTTP_DEFAULTS["extra"]),
    }


def _load_backend(node):
    return {
        "host": _text(node, "host"),
        "port": _int(node, "port", 0),
        "weight": _int(node, "weight", 1),
        "max_fails": _int(node, "max_fails", 1),
        "fail_timeout": _text(node, "fail_timeout", "10s"),
        "backup": _bool(node, "backup"),
        "down": _bool(node, "down"),
    }


def _load_route(node):
    return {
        "uuid": node.get("uuid", ""),
        "enabled": _bool(node, "enabled", True),
        "match": _text(node, "match", "prefix"),
        "path": _text(node, "path", "/"),
        "action": _text(node, "action", "proxy"),
        "target": _text(node, "target"),
        "target_site": _text(node, "target_site"),
        "websocket": _bool(node, "websocket"),
        "host_header": _text(node, "host_header", "client"),
        "custom_host": _text(node, "custom_host"),
        "read_timeout": _text(node, "read_timeout", "60s"),
        "send_timeout": _text(node, "send_timeout", "60s"),
        "buffering": _bool(node, "buffering", True),
        "client_max_body_size": _text(node, "client_max_body_size"),
        "extra": _raw(node, "extra"),
    }


def _load_header(node):
    return {
        "route": _text(node, "route"),
        "direction": _text(node, "direction", "request"),
        "name": _text(node, "name"),
        "value": _raw(node, "value"),
    }


def load_config(xml_path):
    """A missing file is treated like an empty configuration (all defaults, disabled)."""
    root = ET.parse(xml_path).getroot() if os.path.exists(xml_path) else ET.Element("opnsense")
    angie = root.find("./OPNsense/Angie")
    sites = {}
    for node in _children(angie.find("sites") if angie is not None else None, "site"):
        uuid = node.get("uuid", "")
        sites[uuid] = {
            "uuid": uuid,
            "enabled": _bool(node, "enabled", True),
            "name": _text(node, "name"),
            "hostnames": _csv(node, "hostnames"),
            "listen": _csv(node, "listen"),
            "default_server": _bool(node, "default_server"),
            "algorithm": _text(node, "algorithm", "round_robin"),
            "keepalive": _int(node, "keepalive", 0),
            "extra": _raw(node, "extra"),
            "backends": [],
            "routes": [],
            "headers": [],
        }
    for tag, group, key, build in (
        ("backend", "backends", "backends", _load_backend),
        ("route", "routes", "routes", _load_route),
        ("header", "headers", "headers", _load_header),
    ):
        container = angie.find(group) if angie is not None else None
        for node in _children(container, tag):
            site = sites.get(_text(node, "site"))
            if site is not None:  # entries pointing at a missing site are ignored
                site[key].append(build(node))
    modules = []
    for node in _children(angie.find("modules") if angie is not None else None, "module"):
        modules.append({
            "file": _text(node, "file"),
            "enabled": _bool(node, "enabled", True),
            "order": _int(node, "order", 0),
        })
    modules.sort(key=lambda m: (m["order"] if isinstance(m["order"], int) else 0, m["file"]))
    general = angie.find("general") if angie is not None else None
    return {
        "enabled": _bool(general, "enabled"),
        "http": _load_http(angie),
        "sites": sorted(sites.values(), key=lambda s: s["name"]),
        "modules": modules,
    }

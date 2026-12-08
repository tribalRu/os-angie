"""Dynamic module discovery and load_module generation."""

import os
import re
from dataclasses import dataclass

from .serialize import UnsafeValue

MODULES_DIR = "/usr/local/etc/angie/modules"
_FILE_RE = re.compile(r"^[A-Za-z0-9_.-]+\.so$")

# file name -> (description, required modules that must be loaded before it)
KNOWN = {
    "ndk_http_module.so": ("NGINX Development Kit (required by lua and set-misc)", ()),
    "ngx_http_lua_module.so": ("Lua scripting (needs the NDK module loaded first)", ("ndk_http_module.so",)),
    "ngx_http_js_module.so": ("njs: JavaScript for HTTP", ()),
    "ngx_stream_js_module.so": ("njs: JavaScript for stream", ()),
    "ngx_http_brotli_filter_module.so": ("Brotli compression", ()),
    "ngx_http_brotli_static_module.so": ("Brotli pre-compressed files", ()),
    "ngx_http_geoip2_module.so": ("GeoIP2 lookups", ()),
    "ngx_http_headers_more_filter_module.so": ("More control over request and response headers", ()),
    "ngx_http_modsecurity_module.so": ("ModSecurity 3 WAF connector", ()),
    "ngx_http_auth_jwt_module.so": ("JWT authentication", ()),
}


@dataclass
class ModuleInfo:
    file: str
    known: bool
    description: str
    requires: tuple


def discover(modules_dir=MODULES_DIR):
    try:
        names = sorted(os.listdir(modules_dir))
    except OSError:
        return []
    found = []
    for name in names:
        if not name.endswith(".so") or not os.path.isfile(os.path.join(modules_dir, name)):
            continue
        description, requires = KNOWN.get(name, ("", ()))
        found.append(ModuleInfo(name, name in KNOWN, description, tuple(requires)))
    return found


def load_directives(selected, available):
    """load_module lines for the enabled entries, ordered; raises UnsafeValue on any problem."""
    installed = {m.file: m for m in available}
    entries = sorted(
        (m for m in selected if m.get("enabled")),
        key=lambda m: (m["order"] if isinstance(m["order"], int) else 0, m["file"]),
    )
    loaded = []
    lines = []
    for entry in entries:
        name = entry["file"]
        if not isinstance(name, str) or not _FILE_RE.match(name):
            raise UnsafeValue(f"invalid module file name: {name!r}")
        info = installed.get(name)
        if info is None:
            raise UnsafeValue(f"module is not installed: {name}")
        for required in info.requires:
            if required not in loaded:
                raise UnsafeValue(f"module {name} requires {required} to be enabled and ordered before it")
        loaded.append(name)
        lines.append(f"load_module modules/{name};")
    return lines

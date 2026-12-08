"""Value serializers: turn user-supplied values into safe Angie config tokens.

Every function raises UnsafeValue for anything it is not sure about. Values are never
"fixed": the only normalizations are lower-casing of host names and bracketing of IPv6
addresses in URL context.
"""

import ipaddress
import re


class UnsafeValue(ValueError):
    """Value cannot be written into the configuration safely."""


_LABEL = r"[a-z0-9_](?:[a-z0-9_-]{0,61}[a-z0-9_])?"
_HOSTNAME_RE = re.compile(rf"^(?:\*\.)?{_LABEL}(?:\.{_LABEL})*(?:\.\*)?$")
_PLAIN_HOST_RE = re.compile(rf"^{_LABEL}(?:\.{_LABEL})*$")
_TOKEN_RE = re.compile(r"^[A-Za-z0-9._:/@*-]+$")
_SIZE_RE = re.compile(r"^\d+[kKmMgG]?$")
_SECONDS_RE = re.compile(r"^\d+[smh]?$")
_PREFIX_PATH_RE = re.compile(r"^/[A-Za-z0-9._~%/@:+,=-]*$")
_MATCH_TYPES = ("prefix", "exact", "regex", "regex_nocase")


def _require_str(value, what):
    if not isinstance(value, str):
        raise UnsafeValue(f"{what}: string expected")
    return value


def _has_control(value: str) -> bool:
    return any(ord(c) < 0x20 or ord(c) == 0x7F for c in value)


def hostname(value):
    value = _require_str(value, "hostname").lower()
    if not value or len(value) > 253 or not value.isascii():
        raise UnsafeValue(f"invalid host name: {value!r} (use punycode for IDN)")
    if value == "_":
        return value
    if not _HOSTNAME_RE.match(value):
        raise UnsafeValue(f"invalid host name: {value!r}")
    return value


def port(value):
    if isinstance(value, bool):
        raise UnsafeValue("invalid port")
    if isinstance(value, str):
        if not value.isascii() or not value.isdigit():
            raise UnsafeValue(f"invalid port: {value!r}")
        value = int(value)
    if not isinstance(value, int) or not 1 <= value <= 65535:
        raise UnsafeValue(f"invalid port: {value!r}")
    return value


def listen(value):
    value = _require_str(value, "listen")
    if value.isascii() and value.isdigit():
        port(value)
        return value
    if value.startswith("["):
        m = re.match(r"^\[([0-9A-Fa-f:.]+)\]:(\d+)$", value)
        if not m:
            raise UnsafeValue(f"invalid listen value: {value!r}")
        try:
            ipaddress.IPv6Address(m.group(1))
        except ValueError as exc:
            raise UnsafeValue(f"invalid IPv6 address: {value!r}") from exc
        port(m.group(2))
        return value
    m = re.match(r"^(\d{1,3}(?:\.\d{1,3}){3}):(\d+)$", value)
    if not m:
        raise UnsafeValue(f"invalid listen value: {value!r}")
    try:
        ipaddress.IPv4Address(m.group(1))
    except ValueError as exc:
        raise UnsafeValue(f"invalid IPv4 address: {value!r}") from exc
    port(m.group(2))
    return value


def token(value):
    value = _require_str(value, "token")
    if not _TOKEN_RE.match(value):
        raise UnsafeValue(f"invalid token: {value!r}")
    return value


def size(value):
    value = _require_str(value, "size")
    if not _SIZE_RE.match(value):
        raise UnsafeValue(f"invalid size: {value!r}")
    return value


def seconds(value):
    value = _require_str(value, "time")
    if not _SECONDS_RE.match(value):
        raise UnsafeValue(f"invalid time value: {value!r}")
    return value


def _escape(value: str) -> str:
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def quoted(value, allow_vars=False):
    """Double-quoted string. Angie has no escape for '$', so it is refused unless the caller
    explicitly wants variable expansion (header values, return text)."""
    value = _require_str(value, "string")
    if _has_control(value):
        raise UnsafeValue("control characters are not allowed")
    if "$" in value and not allow_vars:
        raise UnsafeValue("'$' is not allowed here (variables are not expanded in this field)")
    return _escape(value)


def url_host(value):
    value = _require_str(value, "host")
    candidate = value[1:-1] if value.startswith("[") and value.endswith("]") else value
    if ":" in candidate:
        try:
            ipaddress.IPv6Address(candidate)
        except ValueError as exc:
            raise UnsafeValue(f"invalid IPv6 address: {value!r}") from exc
        return f"[{candidate}]"
    if value != candidate:
        raise UnsafeValue(f"invalid host: {value!r}")
    if re.match(r"^\d+(?:\.\d+){3}$", value):
        try:
            return str(ipaddress.IPv4Address(value))
        except ValueError as exc:
            raise UnsafeValue(f"invalid IPv4 address: {value!r}") from exc
    lowered = value.lower()
    if not lowered.isascii() or not _PLAIN_HOST_RE.match(lowered) or len(lowered) > 253:
        raise UnsafeValue(f"invalid host: {value!r}")
    return lowered


def location_path(value, match):
    value = _require_str(value, "path")
    if match not in _MATCH_TYPES:
        raise UnsafeValue(f"invalid match type: {match!r}")
    if match in ("prefix", "exact"):
        if not _PREFIX_PATH_RE.match(value):
            raise UnsafeValue(f"invalid path: {value!r}")
        return value
    if not value or _has_control(value):
        raise UnsafeValue("invalid regular expression")
    return _escape(value)


_HEADER_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9-]{0,63}$")
_TARGET_RE = re.compile(
    r"^(https?)://(\[[0-9A-Fa-f:.]+\]|[^/:\s\[\]]+)(?::(\d{1,5}))?(/[A-Za-z0-9._~%/@:+,=-]*)?$"
)


def header_name(value):
    value = _require_str(value, "header name")
    if not _HEADER_NAME_RE.match(value):
        raise UnsafeValue(f"invalid header name: {value!r}")
    return value


def proxy_target(value):
    """http(s)://host[:port][/path] for proxy_pass (no query string)."""
    value = _require_str(value, "target URL")
    m = _TARGET_RE.match(value)
    if not m:
        raise UnsafeValue(f"invalid target URL: {value!r}")
    scheme, host, port_text, path = m.groups()
    result = f"{scheme}://{url_host(host)}"
    if port_text is not None:
        result += f":{port(port_text)}"
    return result + (path or "")


def status_code(value):
    if isinstance(value, bool):
        raise UnsafeValue("invalid status code")
    if isinstance(value, str):
        if not value.isascii() or not value.isdigit():
            raise UnsafeValue(f"invalid status code: {value!r}")
        value = int(value)
    if not isinstance(value, int) or not 100 <= value <= 599:
        raise UnsafeValue(f"invalid status code: {value!r}")
    return value

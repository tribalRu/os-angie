"""Detect listen addresses that other processes already hold (parsed from `sockstat -46 -l`)."""

import re
from dataclasses import dataclass

_LISTEN_RE = re.compile(
    r"^(?:(?P<bare>\d{1,5})|(?P<v4>\d{1,3}(?:\.\d{1,3}){3}):(?P<p4>\d{1,5})|\[(?P<v6>[0-9A-Fa-f:.]+)\]:(?P<p6>\d{1,5}))$"
)


@dataclass
class Conflict:
    listen: str
    process: str
    pid: int


def parse_sockstat(output):
    """TCP listening sockets: dicts with user, command, pid, proto, local_address, local_port."""
    rows = []
    for line in (output or "").splitlines():
        parts = line.split()
        if len(parts) < 7 or not parts[4].startswith("tcp") or not parts[2].isdigit():
            continue
        address, _, port = parts[5].rpartition(":")
        if not address or not port.isdigit():
            continue
        rows.append({
            "user": parts[0], "command": parts[1], "pid": int(parts[2]), "proto": parts[4],
            "local_address": address, "local_port": int(port),
        })
    return rows


def _parse_listen(entry):
    m = _LISTEN_RE.match(entry.strip()) if isinstance(entry, str) else None
    if not m:
        return None
    if m.group("bare"):
        return 4, "0.0.0.0", int(m.group("bare"))
    if m.group("v4"):
        return 4, m.group("v4"), int(m.group("p4"))
    return 6, m.group("v6"), int(m.group("p6"))


def _is_wildcard(address):
    return address in ("*", "0.0.0.0", "::")


def _families(proto):
    return {"tcp4": {4}, "tcp6": {6}, "tcp46": {4, 6}}.get(proto, set())


def find_conflicts(listens, sockstat_output, own_pids):
    """Listen entries (e.g. '0.0.0.0:443') that a process outside `own_pids` already holds."""
    rows = parse_sockstat(sockstat_output)
    found = []
    seen = set()
    for entry in listens:
        parsed = _parse_listen(entry)
        if parsed is None:
            continue
        family, address, port = parsed
        for row in rows:
            if row["pid"] in own_pids or row["local_port"] != port or family not in _families(row["proto"]):
                continue
            if not (row["local_address"] == address or _is_wildcard(row["local_address"]) or _is_wildcard(address)):
                continue
            key = (entry, row["pid"])
            if key not in seen:
                seen.add(key)
                found.append(Conflict(entry, row["command"], row["pid"]))
    return found

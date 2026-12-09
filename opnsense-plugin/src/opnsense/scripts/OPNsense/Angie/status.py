#!/usr/local/bin/python3
"""Status script for os-angie on OPNsense 26.7.10."""

import json
import os
import subprocess
import sys

import reconfigure

RC_SCRIPT = "/usr/local/etc/rc.d/os_angie"
PIDFILE = "/var/run/os-angie.pid"


def build_status(running, pid, saved, applied, unapplied):
    """Pure function: the JSON document returned to the UI."""
    active = []
    if running and applied and applied.get("enabled"):
        active = list(applied.get("listens", []))
    return {
        "status": "ok",
        "running": running,
        "pid": pid,
        "active_listens": active,
        "saved": {"enabled": bool(saved["enabled"]), "sites": sum(1 for s in saved["sites"] if s["enabled"])},
        "applied": applied,
        "unapplied_changes": unapplied,
    }


def main() -> int:
    saved = reconfigure.load_saved()
    applied = reconfigure.read_applied_meta()
    proc = subprocess.run([RC_SCRIPT, "onestatus"], capture_output=True, text=True, check=False)
    running = proc.returncode == 0
    pid = None
    if running and os.path.exists(PIDFILE):
        try:
            with open(PIDFILE, "r", encoding="utf-8") as f:
                pid = int(f.read().strip())
        except Exception:
            pid = None
    unapplied = reconfigure.unapplied_changes(saved, applied)
    print(json.dumps(build_status(running, pid, saved, applied, unapplied)))
    return 0


if __name__ == "__main__":
    sys.exit(main())

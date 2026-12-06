#!/usr/local/bin/python3
"""Status script for os-angie on OPNsense 26.7.10."""

import json
import os
import subprocess
import sys

from reconfigure import read_saved_settings

RC_SCRIPT = "/usr/local/etc/rc.d/os_angie"
PIDFILE = "/var/run/os-angie.pid"
APPLIED_META = "/usr/local/etc/angie/os-angie.applied.json"


def main() -> int:
    saved = read_saved_settings()
    applied = None
    if os.path.exists(APPLIED_META):
        try:
            with open(APPLIED_META, "r", encoding="utf-8") as f:
                applied = json.load(f)
        except Exception:
            applied = None

    proc = subprocess.run([RC_SCRIPT, "onestatus"], capture_output=True, text=True, check=False)
    running = proc.returncode == 0
    pid = None
    if running and os.path.exists(PIDFILE):
        try:
            with open(PIDFILE, "r", encoding="utf-8") as f:
                pid = int(f.read().strip())
        except Exception:
            pid = None

    active_listen = None
    if running and applied and applied.get("enabled"):
        active_listen = f"{applied['listen_address']}:{applied['listen_port']}"

    unapplied_changes = (saved != applied) if applied is not None else bool(saved.get("enabled"))

    print(
        json.dumps(
            {
                "status": "ok",
                "running": running,
                "pid": pid,
                "active_listen": active_listen,
                "saved": saved,
                "applied": applied,
                "unapplied_changes": unapplied_changes,
            }
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())

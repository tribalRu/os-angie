#!/usr/local/bin/python3
"""Transactional reconfigure script for os-angie on OPNsense 26.7.10.

Implements SPEC.md guarantees:
- Generates candidate config and tests it with `angie -t` before activation.
- Never replaces active config or restarts service if candidate validation fails.
- If start or reload fails (e.g. port occupied by another process), restores previous
  active config and rc.conf.d state, does NOT stop foreign processes, and reports error.
"""

import argparse
import fcntl
import ipaddress
import json
import os
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET

CONFIG_XML = "/conf/config.xml"
ANGIE_BIN = "/usr/local/sbin/angie"
RC_SCRIPT = "/usr/local/etc/rc.d/os_angie"
RC_CONF_D = "/etc/rc.conf.d/os_angie"
ACTIVE_CONF = "/usr/local/etc/angie/os-angie.conf"
CANDIDATE_CONF = "/usr/local/etc/angie/os-angie.conf.candidate"
BACKUP_CONF = "/usr/local/etc/angie/os-angie.conf.bak"
APPLIED_META = "/usr/local/etc/angie/os-angie.applied.json"
PIDFILE = "/var/run/os-angie.pid"
LOCKFILE = "/var/run/os-angie.lock"

# NOTE: validation rules below must stay in sync with models/OPNsense/Angie/Angie.php
# (performValidation) and with server.ts (simulator).
UNSAFE_RE = re.compile(r"[;\s{}#\r\n\"'`$]")
HOSTNAME_LABEL_RE = re.compile(r"^[a-zA-Z0-9]([a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?$")


def is_valid_ip(val: str) -> bool:
    try:
        ipaddress.ip_address(val)
        return True
    except ValueError:
        return False


def is_valid_hostname(val: str) -> bool:
    if not val or len(val) > 253 or "://" in val or "/" in val:
        return False
    labels = val.split(".")
    return all(HOSTNAME_LABEL_RE.match(lbl) for lbl in labels)


def read_saved_settings() -> dict:
    defaults = {
        "enabled": False,
        "listen_address": "127.0.0.1",
        "listen_port": 8080,
        "server_name": "app.opnsense.local",
        "backend_host": "127.0.0.1",
        "backend_port": 3000,
    }
    if not os.path.exists(CONFIG_XML):
        return defaults

    tree = ET.parse(CONFIG_XML)
    root = tree.getroot()
    node = root.find("./OPNsense/Angie/general")
    if node is None:
        return defaults

    def get_text(tag: str, fallback: str) -> str:
        el = node.find(tag)
        return el.text.strip() if el is not None and el.text else fallback

    return {
        "enabled": get_text("enabled", "0") in ("1", "true", "yes", "YES"),
        "listen_address": get_text("listen_address", defaults["listen_address"]),
        "listen_port": int(get_text("listen_port", str(defaults["listen_port"]))),
        "server_name": get_text("server_name", defaults["server_name"]).lower(),
        "backend_host": get_text("backend_host", defaults["backend_host"]),
        "backend_port": int(get_text("backend_port", str(defaults["backend_port"]))),
    }


def validate_settings(cfg: dict) -> list:
    errors = []
    listen_addr = cfg["listen_address"]
    listen_port = cfg["listen_port"]
    server_name = cfg["server_name"]
    backend_host = cfg["backend_host"]
    backend_port = cfg["backend_port"]

    if UNSAFE_RE.search(listen_addr) or not is_valid_ip(listen_addr):
        errors.append("Invalid listen_address")
    if not (1 <= listen_port <= 65535):
        errors.append("Invalid listen_port")
    if UNSAFE_RE.search(server_name) or not is_valid_hostname(server_name):
        errors.append("Invalid server_name")
    if UNSAFE_RE.search(backend_host) or not (is_valid_ip(backend_host) or is_valid_hostname(backend_host)):
        errors.append("Invalid backend_host")
    if not (1 <= backend_port <= 65535):
        errors.append("Invalid backend_port")
    return errors


def render_angie_conf(cfg: dict) -> str:
    listen_addr = cfg["listen_address"]
    listen_directive = (
        f"[{listen_addr}]:{cfg['listen_port']}" if ":" in listen_addr else f"{listen_addr}:{cfg['listen_port']}"
    )
    backend_host = cfg["backend_host"]
    upstream_host = f"[{backend_host}]" if ":" in backend_host else backend_host

    return f"""# Managed by OPNsense os-angie plugin. Do not edit manually.
worker_processes  1;
pid               {PIDFILE};
error_log         /var/log/angie/os-angie-error.log warn;

events {{
    worker_connections  1024;
}}

http {{
    default_type  application/octet-stream;
    access_log    /var/log/angie/os-angie-access.log;

    server {{
        listen       {listen_directive};
        server_name  {cfg['server_name']};

        location / {{
            proxy_pass          http://{upstream_host}:{cfg['backend_port']};
            proxy_http_version  1.1;
            proxy_set_header    Host $host;
            proxy_set_header    X-Real-IP $remote_addr;
            proxy_set_header    X-Forwarded-For $proxy_add_x_forwarded_for;
            proxy_set_header    X-Forwarded-Proto $scheme;
        }}
    }}
}}
"""


def run_cmd(cmd: list) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, check=False)


def is_running() -> bool:
    proc = run_cmd([RC_SCRIPT, "onestatus"])
    return proc.returncode == 0


def write_rc_enable(enabled: bool) -> None:
    os.makedirs(os.path.dirname(RC_CONF_D), exist_ok=True)
    val = "YES" if enabled else "NO"
    with open(RC_CONF_D, "w", encoding="utf-8") as f:
        f.write(f'os_angie_enable="{val}"\n')


def read_rc_enable() -> str:
    if not os.path.exists(RC_CONF_D):
        return ""
    with open(RC_CONF_D, "r", encoding="utf-8") as f:
        return f.read()


def restore_rc_enable(previous: str) -> None:
    if previous == "":
        if os.path.exists(RC_CONF_D):
            os.remove(RC_CONF_D)
    else:
        with open(RC_CONF_D, "w", encoding="utf-8") as f:
            f.write(previous)


def save_applied_meta(cfg: dict) -> None:
    with open(APPLIED_META, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)


APPLY_LOG = "/var/log/angie/os-angie-apply.log"


def summarize_angie_error(text: str) -> str:
    """Keep only the meaningful [emerg]/[alert]/[crit] lines of angie output for the UI."""
    lines = []
    for raw in (text or "").splitlines():
        line = raw.strip()
        if re.search(r"\[(emerg|alert|crit)\]", line):
            line = re.sub(r"^angie:\s*", "", line)
            if line not in lines:  # angie retries bind() several times; show each message once
                lines.append(line)
    return "; ".join(lines) if lines else (text or "").strip()


def log_apply(message: str, detail: str = "") -> None:
    try:
        with open(APPLY_LOG, "a", encoding="utf-8") as f:
            f.write(f"{message}\n{detail.strip()}\n---\n" if detail else f"{message}\n---\n")
    except OSError:
        pass


def output_json(payload: dict) -> int:
    print(json.dumps(payload))
    return 0


def handle_disable(cfg: dict) -> int:
    """Apply with the service disabled.

    Deliberately independent of the candidate check: a broken or unreachable backend setting
    must never prevent stopping the managed instance. Only os-angie is stopped.
    """
    prev_rc = read_rc_enable()
    write_rc_enable(False)
    if is_running():
        stop_res = run_cmd([RC_SCRIPT, "onestop"])
        if is_running():
            restore_rc_enable(prev_rc)
            detail = (stop_res.stderr or stop_res.stdout or "").strip()
            log_apply("Failed to stop os-angie", detail)
            return output_json({
                "status": "error",
                "message": f"Failed to stop os-angie: {summarize_angie_error(detail)}",
            })
    save_applied_meta(cfg)
    return output_json({"status": "ok", "message": "Configuration applied; managed Angie is disabled and stopped."})


def handle_reconfigure() -> int:
    os.makedirs(os.path.dirname(ACTIVE_CONF), exist_ok=True)
    os.makedirs("/var/log/angie", exist_ok=True)

    try:
        cfg = read_saved_settings()
    except Exception as exc:
        return output_json({"status": "error", "message": f"Failed to read config.xml: {exc}"})

    if not cfg["enabled"]:
        return handle_disable(cfg)

    errors = validate_settings(cfg)
    if errors:
        return output_json({"status": "error", "message": "; ".join(errors)})

    candidate_text = render_angie_conf(cfg)
    with open(CANDIDATE_CONF, "w", encoding="utf-8") as f:
        f.write(candidate_text)
    os.chmod(CANDIDATE_CONF, 0o640)

    # Step 1: Test candidate config BEFORE touching active config or running service
    test_res = run_cmd([ANGIE_BIN, "-t", "-c", CANDIDATE_CONF])
    if test_res.returncode != 0:
        if os.path.exists(CANDIDATE_CONF):
            os.remove(CANDIDATE_CONF)
        raw_detail = (test_res.stderr or test_res.stdout or "angie -t failed").strip()
        log_apply("Candidate configuration check failed", raw_detail)
        err_detail = summarize_angie_error(raw_detail)
        return output_json({
            "status": "error",
            "message": f"Candidate configuration check failed; active config unchanged: {err_detail}",
        })

    # Step 2: Back up active config and rc.conf.d before activation
    had_active = os.path.exists(ACTIVE_CONF)
    if had_active:
        shutil.copy2(ACTIVE_CONF, BACKUP_CONF)
    prev_rc = read_rc_enable()

    # Step 3: Atomically move candidate into active config
    os.replace(CANDIDATE_CONF, ACTIVE_CONF)

    # Step 4: Enabled -> start or reload, with full rollback on bind/start/reload error
    write_rc_enable(True)
    already_running = is_running()
    action_cmd = [RC_SCRIPT, "reload"] if already_running else [RC_SCRIPT, "start"]
    act_res = run_cmd(action_cmd)

    if act_res.returncode != 0:
        # Roll back active config and rc.conf.d immediately
        if had_active and os.path.exists(BACKUP_CONF):
            os.replace(BACKUP_CONF, ACTIVE_CONF)
        elif not had_active and os.path.exists(ACTIVE_CONF):
            os.remove(ACTIVE_CONF)
        restore_rc_enable(prev_rc)
        raw_detail = (act_res.stderr or act_res.stdout or "Service activation failed").strip()
        log_apply("Service activation failed", raw_detail)
        err_detail = summarize_angie_error(raw_detail)
        return output_json({
            "status": "error",
            "message": f"Service activation failed (previous configuration restored): {err_detail}",
        })

    if os.path.exists(BACKUP_CONF):
        os.remove(BACKUP_CONF)
    save_applied_meta(cfg)
    verb = "reloaded" if already_running else "started"
    return output_json({
        "status": "ok",
        "message": f"Configuration validated and os-angie {verb} on {cfg['listen_address']}:{cfg['listen_port']}.",
    })


def read_applied_meta():
    if not os.path.exists(APPLIED_META):
        return None
    try:
        with open(APPLIED_META, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def handle_start() -> int:
    """Runtime-only start of the LAST APPLIED configuration.

    Never applies saved (draft) settings: Save/Apply separation is preserved.
    The boot flag (rc.conf.d) is not touched, so after a reboot the state follows
    the last applied configuration.
    """
    applied = read_applied_meta()
    if not os.path.exists(ACTIVE_CONF) or not applied or not applied.get("enabled"):
        return output_json({
            "status": "error",
            "message": "No enabled applied configuration. Enable the service, Save and click Apply first.",
        })
    if is_running():
        return output_json({"status": "ok", "message": "os-angie is already running."})
    res = run_cmd([RC_SCRIPT, "onestart"])
    if res.returncode == 0:
        return output_json({"status": "ok", "message": "os-angie started."})
    return output_json({"status": "error", "message": (res.stderr or res.stdout).strip()})


def handle_stop() -> int:
    """Runtime-only stop of the managed instance (never touches foreign processes)."""
    res = run_cmd([RC_SCRIPT, "onestop"])
    if res.returncode == 0 or not is_running():
        return output_json({"status": "ok", "message": "os-angie stopped."})
    return output_json({"status": "error", "message": (res.stderr or res.stdout).strip()})


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--action", choices=["reconfigure", "start", "stop"], default="reconfigure")
    args = parser.parse_args()

    # Serialize all state-changing actions (concurrent Apply/Start/Stop would race on
    # candidate/backup files and rc.conf.d).
    os.makedirs(os.path.dirname(LOCKFILE), exist_ok=True)
    with open(LOCKFILE, "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return output_json({"status": "error", "message": "Another os-angie operation is in progress."})

        if args.action == "reconfigure":
            return handle_reconfigure()
        if args.action == "stop":
            return handle_stop()
        return handle_start()


if __name__ == "__main__":
    sys.exit(main())

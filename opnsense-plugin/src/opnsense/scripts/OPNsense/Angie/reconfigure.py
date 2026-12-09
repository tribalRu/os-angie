#!/usr/local/bin/python3
"""Transactional reconfigure script for os-angie on OPNsense 26.7.10.

Guarantees (see docs/SPEC.md and the stage 1 design):
- The candidate configuration is generated from config.xml (angie_lib) and tested with
  `angie -t` before activation; the active config is never replaced if that fails.
- If start/reload fails (e.g. a port is held by another process) the previous active config
  and rc.conf.d state are restored and foreign processes are never stopped.
- Disabling the service never depends on the candidate check.
- preview / diff / validate / conflicts / modules never change the running service.
"""

import argparse
import difflib
import fcntl
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time

from angie_lib import loader
from angie_lib import modules as modules_lib
from angie_lib import preflight
from angie_lib import render as render_lib
from angie_lib.serialize import UnsafeValue

CONFIG_XML = "/conf/config.xml"
ANGIE_BIN = "/usr/local/sbin/angie"
RC_SCRIPT = "/usr/local/etc/rc.d/os_angie"
RC_CONF_D = "/etc/rc.conf.d/os_angie"
ACTIVE_CONF = "/usr/local/etc/angie/os-angie.conf"
CANDIDATE_CONF = "/usr/local/etc/angie/os-angie.conf.candidate"
BACKUP_CONF = "/usr/local/etc/angie/os-angie.conf.bak"
PREVIEW_CONF = "/usr/local/etc/angie/os-angie.conf.preview"
APPLIED_META = "/usr/local/etc/angie/os-angie.applied.json"
PIDFILE = "/var/run/os-angie.pid"
LOCKFILE = "/var/run/os-angie.lock"
APPLY_LOG = "/var/log/angie/os-angie-apply.log"
MODULES_DIR = modules_lib.MODULES_DIR
SOCKSTAT = "/usr/bin/sockstat"
PGREP = "/bin/pgrep"


def run_cmd(cmd: list) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, check=False)


def is_running() -> bool:
    return run_cmd([RC_SCRIPT, "onestatus"]).returncode == 0


def load_saved() -> dict:
    return loader.load_config(CONFIG_XML)


def render_cfg(cfg: dict) -> str:
    """Rendered configuration text; raises UnsafeValue when the settings cannot be written safely."""
    return render_lib.render(cfg, render_lib.Paths(pid=PIDFILE, modules_dir=MODULES_DIR))


def config_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def safe_hash(cfg: dict):
    try:
        return config_hash(render_cfg(cfg))
    except UnsafeValue:
        return None


def enabled_listens(cfg: dict) -> list:
    return [entry for site in cfg["sites"] if site["enabled"] for entry in site["listen"]]


def read_applied_meta():
    if not os.path.exists(APPLIED_META):
        return None
    try:
        with open(APPLIED_META, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def save_applied_meta(cfg: dict) -> None:
    """Only non-sensitive facts are stored: no extras, headers or values from the settings."""
    meta = {
        "enabled": bool(cfg["enabled"]),
        "config_sha256": safe_hash(cfg),
        "sites": sum(1 for s in cfg["sites"] if s["enabled"]),
        "listens": enabled_listens(cfg),
        "applied_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
    }
    with open(APPLIED_META, "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2)


def unapplied_changes(saved: dict, applied) -> bool:
    """Saved settings differ from what was last applied (compared by rendered-config hash)."""
    if applied is None:
        return bool(saved["enabled"])
    if bool(saved["enabled"]) != bool(applied.get("enabled")):
        return True
    return safe_hash(saved) != applied.get("config_sha256")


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


def render_saved():
    """(cfg, text, error_payload): error_payload is a ready JSON dict or None."""
    try:
        cfg = load_saved()
    except Exception as exc:
        return None, None, {"status": "error", "message": f"Failed to read config.xml: {exc}"}
    try:
        return cfg, render_cfg(cfg), None
    except UnsafeValue as exc:
        return cfg, None, {"status": "error", "message": f"Configuration rejected: {exc}"}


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
    os.makedirs(os.path.dirname(APPLY_LOG), exist_ok=True)

    try:
        cfg = load_saved()
    except Exception as exc:
        return output_json({"status": "error", "message": f"Failed to read config.xml: {exc}"})

    if not cfg["enabled"]:
        return handle_disable(cfg)

    try:
        candidate_text = render_cfg(cfg)
    except UnsafeValue as exc:
        log_apply("Configuration rejected", str(exc))
        return output_json({"status": "error", "message": f"Configuration rejected: {exc}"})

    with open(CANDIDATE_CONF, "w", encoding="utf-8") as f:
        f.write(candidate_text)
    os.chmod(CANDIDATE_CONF, 0o640)

    # Step 1: test the candidate BEFORE touching the active config or the running service
    test_res = run_cmd([ANGIE_BIN, "-t", "-c", CANDIDATE_CONF])
    if test_res.returncode != 0:
        if os.path.exists(CANDIDATE_CONF):
            os.remove(CANDIDATE_CONF)
        raw_detail = (test_res.stderr or test_res.stdout or "angie -t failed").strip()
        log_apply("Candidate configuration check failed", raw_detail)
        return output_json({
            "status": "error",
            "message": "Candidate configuration check failed; active config unchanged: "
                       + summarize_angie_error(raw_detail),
        })

    # Step 2: back up active config and rc.conf.d before activation
    had_active = os.path.exists(ACTIVE_CONF)
    if had_active:
        shutil.copy2(ACTIVE_CONF, BACKUP_CONF)
    prev_rc = read_rc_enable()

    # Step 3: atomically move the candidate into the active config
    os.replace(CANDIDATE_CONF, ACTIVE_CONF)

    # Step 4: start or reload, with full rollback on bind/start/reload error
    write_rc_enable(True)
    already_running = is_running()
    act_res = run_cmd([RC_SCRIPT, "reload"] if already_running else [RC_SCRIPT, "start"])

    if act_res.returncode != 0:
        if had_active and os.path.exists(BACKUP_CONF):
            os.replace(BACKUP_CONF, ACTIVE_CONF)
        elif not had_active and os.path.exists(ACTIVE_CONF):
            os.remove(ACTIVE_CONF)
        restore_rc_enable(prev_rc)
        raw_detail = (act_res.stderr or act_res.stdout or "Service activation failed").strip()
        log_apply("Service activation failed", raw_detail)
        return output_json({
            "status": "error",
            "message": "Service activation failed (previous configuration restored): "
                       + summarize_angie_error(raw_detail),
        })

    if os.path.exists(BACKUP_CONF):
        os.remove(BACKUP_CONF)
    save_applied_meta(cfg)
    verb = "reloaded" if already_running else "started"
    count = sum(1 for s in cfg["sites"] if s["enabled"])
    return output_json({
        "status": "ok",
        "message": f"Configuration validated and os-angie {verb} ({count} active site(s)).",
    })


def handle_preview() -> int:
    cfg, text, error = render_saved()
    if error:
        return output_json(error)
    return output_json({"status": "ok", "config": text, "enabled": cfg["enabled"]})


def handle_diff() -> int:
    cfg, text, error = render_saved()
    if error:
        return output_json(error)
    active = ""
    if os.path.exists(ACTIVE_CONF):
        with open(ACTIVE_CONF, "r", encoding="utf-8") as f:
            active = f.read()
    diff = "".join(difflib.unified_diff(active.splitlines(True), text.splitlines(True), "active", "saved"))
    return output_json({"status": "ok", "diff": diff, "changed": active != text, "enabled": cfg["enabled"]})


def handle_validate() -> int:
    """`angie -t` on the saved settings without activating anything."""
    cfg, text, error = render_saved()
    if error:
        return output_json(error)
    os.makedirs(os.path.dirname(PREVIEW_CONF), exist_ok=True)
    try:
        with open(PREVIEW_CONF, "w", encoding="utf-8") as f:
            f.write(text)
        os.chmod(PREVIEW_CONF, 0o640)
        res = run_cmd([ANGIE_BIN, "-t", "-c", PREVIEW_CONF])
    finally:
        if os.path.exists(PREVIEW_CONF):
            os.remove(PREVIEW_CONF)
    raw = (res.stderr or res.stdout or "").strip()
    ok = res.returncode == 0
    return output_json({"status": "ok", "ok": ok, "output": raw, "summary": "" if ok else summarize_angie_error(raw)})


def own_pids() -> set:
    pids = set()
    try:
        with open(PIDFILE, "r", encoding="utf-8") as f:
            master = int(f.read().strip())
    except (OSError, ValueError):
        return pids
    pids.add(master)
    children = run_cmd([PGREP, "-P", str(master)])
    pids.update(int(x) for x in children.stdout.split() if x.isdigit())
    return pids


def handle_conflicts() -> int:
    try:
        cfg = load_saved()
    except Exception as exc:
        return output_json({"status": "error", "message": f"Failed to read config.xml: {exc}"})
    sockets = run_cmd([SOCKSTAT, "-46", "-l"])
    found = preflight.find_conflicts(enabled_listens(cfg), sockets.stdout, own_pids())
    return output_json({
        "status": "ok",
        "conflicts": [{"listen": c.listen, "process": c.process, "pid": c.pid} for c in found],
    })


def handle_modules() -> int:
    return output_json({
        "status": "ok",
        "modules": [
            {"file": m.file, "known": m.known, "description": m.description, "requires": list(m.requires)}
            for m in modules_lib.discover(MODULES_DIR)
        ],
    })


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


LOCKED_ACTIONS = {"reconfigure": handle_reconfigure, "start": handle_start, "stop": handle_stop,
                  "validate": handle_validate}
READ_ACTIONS = {"preview": handle_preview, "diff": handle_diff, "conflicts": handle_conflicts,
                "modules": handle_modules}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--action", choices=sorted({**LOCKED_ACTIONS, **READ_ACTIONS}), default="reconfigure")
    args = parser.parse_args()

    if args.action in READ_ACTIONS:
        return READ_ACTIONS[args.action]()

    # Serialize all state-changing actions (concurrent Apply/Start/Stop would race on
    # candidate/backup files and rc.conf.d).
    os.makedirs(os.path.dirname(LOCKFILE), exist_ok=True)
    with open(LOCKFILE, "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return output_json({"status": "error", "message": "Another os-angie operation is in progress."})
        return LOCKED_ACTIONS[args.action]()


if __name__ == "__main__":
    sys.exit(main())

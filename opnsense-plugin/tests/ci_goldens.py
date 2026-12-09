#!/usr/bin/env python3
"""CI: render every golden input with temporary paths and let the real Angie test the result.

usage: ci_goldens.py [--render-only] [path to angie]
Goldens that need dynamic modules are skipped (the modules are not installed in CI).
"""
import glob
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src", "opnsense", "scripts", "OPNsense", "Angie"))
from angie_lib import render  # noqa: E402


def main():
    render_only = "--render-only" in sys.argv
    angie = next((a for a in sys.argv[1:] if not a.startswith("--")), "angie")
    work = tempfile.mkdtemp(prefix="goldens-")
    paths = render.Paths(pid=f"{work}/angie.pid", error_log=f"{work}/error.log", access_log=f"{work}/access.log",
                         mime_types="/usr/local/etc/angie/mime.types", modules_dir=work)
    failed = tested = 0
    for path in sorted(glob.glob(os.path.join(HERE, "golden", "*.json"))):
        name = os.path.basename(path)[:-5]
        body = json.load(open(path, encoding="utf-8"))
        if "error" in body:
            continue
        if body.get("available_modules"):
            print(f"SKIP {name}: needs dynamic modules")
            continue
        conf = os.path.join(work, f"{name}.conf")
        open(conf, "w", encoding="utf-8").write(render.render(body["cfg"], paths, []))
        if render_only:
            print(f"RENDERED {name}")
            continue
        res = subprocess.run([angie, "-t", "-c", conf], capture_output=True, text=True)
        tested += 1
        if res.returncode == 0:
            print(f"OK   {name}")
        else:
            failed += 1
            print(f"FAIL {name}: {(res.stderr or res.stdout).strip()}")
    print(f"goldens: {tested - failed}/{tested} passed `angie -t`" if not render_only else "goldens: rendered")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())

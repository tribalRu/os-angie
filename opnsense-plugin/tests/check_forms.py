#!/usr/bin/env python3
"""Static consistency check: forms <-> model <-> controllers (and optionally classes in opnsense/core).

usage: check_forms.py [path to opnsense/core src/opnsense/mvc/app]
"""
import glob
import os
import re
import sys
import xml.etree.ElementTree as ET

BASE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src", "opnsense", "mvc", "app")
MODEL = os.path.join(BASE, "models", "OPNsense", "Angie", "Angie.xml")
CTRL = os.path.join(BASE, "controllers", "OPNsense", "Angie")


def array_fields(items):
    found = {}
    for container in items:
        for child in container:
            if child.get("type") == "ArrayField":
                found[child.tag] = (f"{container.tag}.{child.tag}", child)
    return found


def check(core_app=None):
    errors = []
    items = ET.parse(MODEL).getroot().find("items")
    arrays = array_fields(items)

    for form in sorted(glob.glob(os.path.join(CTRL, "forms", "*.xml"))):
        for el in ET.parse(form).getroot().iter("id"):
            parts = el.text.split(".")
            if parts[0] == "angie":
                node = items
                for part in parts[1:]:
                    node = node.find(part) if node is not None else None
            elif parts[0] in arrays and len(parts) == 2:
                node = arrays[parts[0]][1].find(parts[1])
            else:
                node = None
            if node is None:
                errors.append(f"{os.path.basename(form)}: field id {el.text!r} does not resolve in Angie.xml")

    for path in sorted(glob.glob(os.path.join(CTRL, "Api", "*Controller.php"))):
        text = open(path, encoding="utf-8").read()
        name = os.path.basename(path)
        if "extends GridControllerBase" in text:
            grid_path = re.search(r"\$gridPath\s*=\s*'([^']+)'", text)
            grid_key = re.search(r"\$gridKey\s*=\s*'([^']+)'", text)
            fields = re.search(r"\$gridFields\s*=\s*\[([^\]]*)\]", text)
            if not (grid_path and grid_key and fields):
                errors.append(f"{name}: gridPath, gridKey and gridFields must be set")
                continue
            key = grid_key.group(1)
            if key not in arrays or arrays[key][0] != grid_path.group(1):
                errors.append(f"{name}: gridPath {grid_path.group(1)!r}/gridKey {key!r} do not match an ArrayField")
                continue
            for field in re.findall(r"'([^']+)'", fields.group(1)):
                if arrays[key][1].find(field) is None:
                    errors.append(f"{name}: grid field {field!r} is not in the model")
            if not os.path.exists(os.path.join(CTRL, "forms", f"dialog{key.capitalize()}.xml")):
                errors.append(f"{name}: forms/dialog{key.capitalize()}.xml is missing")
        elif "ApiMutableModelControllerBase" in text:
            if not re.search(r"\$internalModelName\s*=\s*'angie'", text):
                errors.append(f"{name}: internalModelName must be 'angie'")

    if core_app:
        for path in glob.glob(os.path.join(BASE, "**", "*.php"), recursive=True):
            for cls in re.findall(r"^use (OPNsense\\[^ ;]+)", open(path, encoding="utf-8").read(), re.M):
                rel = cls.replace("\\", "/") + ".php"
                if cls.startswith("OPNsense/Angie") or cls.startswith("OPNsense\\Angie"):
                    continue
                if not any(os.path.exists(os.path.join(core_app, d, rel)) for d in ("library", "models", "controllers")):
                    errors.append(f"{os.path.relpath(path, BASE)}: class {cls} not found in opnsense/core")
    return errors


if __name__ == "__main__":
    problems = check(sys.argv[1] if len(sys.argv) > 1 else None)
    for problem in problems:
        print("FAIL:", problem)
    print("check_forms: OK" if not problems else f"check_forms: FAILED ({len(problems)})")
    sys.exit(1 if problems else 0)

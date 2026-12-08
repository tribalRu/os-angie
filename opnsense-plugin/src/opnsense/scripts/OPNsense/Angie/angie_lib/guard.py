"""Guard for free-form ("extra") directives.

Mirrors the way Angie/nginx tokenizes configuration so the first token of every statement
(at any nesting depth) can be compared against the denied list, and so an extra can never
close its own block or leave a statement unterminated. The same rules file and the same
algorithm exist in models/OPNsense/Angie/Guard.php; shared vectors keep them in step.
"""

import json
import os

_RULES_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "guard_rules.json")
_WS = " \t\r\n"


def load_rules(path=None):
    with open(path or _RULES_PATH, encoding="utf-8") as handle:
        return json.load(handle)


def _read_token(text, i):
    """Return (next_index, token, error)."""
    n = len(text)
    if text[i] in "\"'":
        quote = text[i]
        j = i + 1
        chars = []
        while j < n:
            if text[j] == "\\" and j + 1 < n:
                chars.append(text[j + 1])
                j += 2
                continue
            if text[j] == quote:
                return j + 1, "".join(chars), None
            chars.append(text[j])
            j += 1
        return n, "", "unterminated quoted string"
    j = i
    chars = []
    while j < n:
        ch = text[j]
        if ch in _WS or ch in ";{}":
            if ch == "{" and j > i and text[j - 1] == "$":
                end = text.find("}", j)  # ${variable}
                if end == -1:
                    return n, "", "unterminated ${variable}"
                chars.append(text[j:end + 1])
                j = end + 1
                continue
            break
        if ch == "\\" and j + 1 < n:
            chars.append(text[j + 1])
            j += 2
            continue
        chars.append(ch)
        j += 1
    return j, "".join(chars), None


def _check_statement(tokens, rules):
    name = tokens[0]
    if name in rules["denied"]:
        return [f'directive "{name}" is not allowed']
    if name in rules["log_directives"]:
        path = tokens[1] if len(tokens) > 1 else ""
        if name == "access_log" and path == "off":
            return []
        parts = path.split("/")
        if not path.startswith(rules["log_dir"]) or ".." in parts:
            return [f'{name}: path must be under {rules["log_dir"]}']
    return []


def check_extra(text, context, rules=None):
    """Return a list of error strings; an empty list means the text is accepted."""
    rules = rules or load_rules()
    if context not in rules["contexts"]:
        return [f"unknown context: {context}"]
    if not isinstance(text, str) or len(text) > rules["max_length"]:
        return [f'text is longer than {rules["max_length"]} characters']
    if any((ord(c) < 0x20 and c not in "\t\r\n") or ord(c) == 0x7F for c in text):
        return ["control characters are not allowed"]
    errors = []
    tokens = []
    depth = 0
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        if ch in _WS:
            i += 1
        elif ch == "#":
            end = text.find("\n", i)
            i = n if end == -1 else end + 1
        elif ch == ";":
            if tokens:
                errors += _check_statement(tokens, rules)
                tokens = []
            i += 1
        elif ch == "{":
            if tokens:
                errors += _check_statement(tokens, rules)
                tokens = []
            depth += 1
            i += 1
        elif ch == "}":
            if tokens:
                errors.append("missing ';' before closing brace")
                tokens = []
            depth -= 1
            if depth < 0:
                errors.append("unbalanced closing brace (text tries to leave its block)")
                return errors
            i += 1
        else:
            i, token, error = _read_token(text, i)
            if error:
                errors.append(error)
                return errors
            tokens.append(token)
    if tokens:
        errors.append("missing ';' at the end")
    if depth != 0:
        errors.append("unbalanced braces (block is not closed)")
    return errors

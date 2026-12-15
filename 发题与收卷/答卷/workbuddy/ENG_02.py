_INT_RE = __import__("re").compile(r"^[+-]?[0-9][0-9_]*$")
_FLOAT_RE = __import__("re").compile(r"^[+-]?(?:[0-9][0-9_]*)?\.[0-9][0-9_]*(?:[eE][+-]?[0-9]+)?$")


def _strip_comment(line: str) -> str:
    """Remove # ... to end of line, but not inside quoted strings."""
    quote = None
    escaped = False
    for i, ch in enumerate(line):
        if quote is not None:
            if quote == '"' and escaped:
                escaped = False
                continue
            if quote == '"' and ch == "\\":
                escaped = True
                continue
            if ch == quote:
                quote = None
        else:
            if ch in ('"', "'"):
                quote = ch
            elif ch == "#":
                return line[:i]
    return line


class _Parser:
    def __init__(self):
        self.errors = []

    def err(self, lineno, msg):
        self.errors.append(f"line {lineno}: {msg}")

    def parse_value(self, text, lineno):
        text = text.strip()
        if not text:
            self.err(lineno, "missing value")
            return None
        if text[0] == '"':
            return self._parse_string(text, lineno, '"')
        if text[0] == "'":
            return self._parse_string(text, lineno, "'")
        if text.startswith("["):
            return self._parse_array(text, lineno)
        if text == "true":
            return True
        if text == "false":
            return False
        if _INT_RE.match(text):
            return int(text.replace("_", ""))
        if _FLOAT_RE.match(text):
            f = float(text.replace("_", ""))
            # A token containing '.' is a float even if integral (3.0).
            return f
        self.err(lineno, f"invalid value {text!r}")
        return None

    def _parse_string(self, text, lineno, quote):
        # text starts with quote
        out = []
        i = 1
        n = len(text)
        while i < n:
            ch = text[i]
            if quote == '"' and ch == "\\":
                if i + 1 >= n:
                    self.err(lineno, "unterminated escape in string")
                    return "".join(out)
                nxt = text[i + 1]
                mapping = {'"': '"', "\\": "\\", "n": "\n", "t": "\t"}
                if nxt not in mapping:
                    self.err(lineno, f"invalid escape \\{nxt}")
                    out.append(nxt)
                else:
                    out.append(mapping[nxt])
                i += 2
                continue
            if ch == quote:
                rest = text[i + 1:].strip()
                if rest:
                    self.err(lineno, f"unexpected trailing characters after string: {rest!r}")
                return "".join(out)
            out.append(ch)
            i += 1
        self.err(lineno, "unterminated string")
        return "".join(out)

    def _parse_array(self, text, lineno):
        vals, i, n = [], 1, len(text)
        while True:
            while i < n and text[i] in " \t":
                i += 1
            if i >= n:
                self.err(lineno, "unterminated array")
                break
            if text[i] == "]":
                i += 1
                if text[i:].strip():
                    self.err(lineno, "unexpected trailing characters after array")
                break
            if text[i] == ",":
                i += 1
                continue
            if text[i] in ('"', "'"):
                val, consumed = self._scan_string_item(text, i, lineno)
                i = consumed
            elif text[i] == "[":
                depth, j = 1, i + 1
                while j < n and depth:
                    if text[j] == "[":
                        depth += 1
                    elif text[j] == "]":
                        depth -= 1
                    j += 1
                if depth:
                    self.err(lineno, "unterminated nested array")
                    break
                val = self.parse_value(text[i:j], lineno)
                i = j
            else:
                j = i
                while j < n and text[j] not in ",]":
                    j += 1
                val = self.parse_value(text[i:j], lineno)
                i = j
            vals.append(val)
            while i < n and text[i] in " \t":
                i += 1
            if i < n and text[i] == ",":
                i += 1
            elif i < n and text[i] == "]":
                i += 1
                if text[i:].strip():
                    self.err(lineno, "unexpected trailing characters after array")
                break
            elif i >= n:
                self.err(lineno, "unterminated array")
                break
            else:
                self.err(lineno, "expected ',' or ']' in array")
                break
        return vals

    def _scan_string_item(self, text, start, lineno):
        quote = text[start]
        out = []
        i = start + 1
        n = len(text)
        while i < n:
            ch = text[i]
            if quote == '"' and ch == "\\":
                if i + 1 >= n:
                    self.err(lineno, "unterminated escape")
                    return "".join(out), n
                nxt = text[i + 1]
                mapping = {'"': '"', "\\": "\\", "n": "\n", "t": "\t"}
                out.append(mapping.get(nxt, nxt))
                if nxt not in mapping:
                    self.err(lineno, f"invalid escape \\{nxt}")
                i += 2
                continue
            if ch == quote:
                return "".join(out), i + 1
            out.append(ch)
            i += 1
        self.err(lineno, "unterminated string in array")
        return "".join(out), n


def _get_or_create_section(data, parts, lineno, parser, declared):
    cur = data
    keypath = []
    for idx, part in enumerate(parts):
        if not part:
            parser.err(lineno, "empty section segment")
            return None
        keypath.append(part)
        path = ".".join(keypath)
        if part in cur:
            existing = cur[part]
            if not isinstance(existing, dict):
                parser.err(lineno, f"section conflicts with existing key {path!r}")
                return None
        else:
            if path in declared:
                # parent implicitly created before its child header: fine
                pass
            cur[part] = {}
        if idx < len(parts) - 1 and path in declared:
            # Re-opening a parent that was explicitly declared is allowed only
            # as an ancestor, not as a duplicate header of the same path.
            pass
        cur = cur[part]
    path = ".".join(parts)
    if path in declared:
        parser.err(lineno, f"duplicate section {path!r}")
        return None
    declared.add(path)
    return cur


def _flatten_leaves(data, prefix=""):
    leaves = {}
    for k, v in data.items():
        path = f"{prefix}.{k}" if prefix else k
        if isinstance(v, dict):
            leaves.update(_flatten_leaves(v, path))
        else:
            leaves[path] = v
    return leaves


def _type_ok(value, expected):
    if expected == "str":
        return isinstance(value, str)
    if expected == "int":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "float":
        return isinstance(value, float)
    if expected == "bool":
        return isinstance(value, bool)
    if expected == "list":
        return isinstance(value, list)
    return False


def validate_toml_schema(config_text: str, schema: dict[str, dict]) -> dict:
    parser = _Parser()
    data = {}
    declared_sections = set()
    current = data
    keys_by_scope = {}

    for lineno, raw in enumerate(config_text.splitlines(), start=1):
        line = _strip_comment(raw).strip()
        if not line:
            continue
        if line.startswith("["):
            if not line.endswith("]"):
                parser.err(lineno, "unterminated section header")
                continue
            inner = line[1:-1].strip()
            parts = [p.strip() for p in inner.split(".")]
            if any(not p for p in parts):
                parser.err(lineno, "empty section segment in header")
                continue
            sec = _get_or_create_section(data, parts, lineno, parser, declared_sections)
            if sec is not None:
                current = sec
            continue
        if "=" not in line:
            parser.err(lineno, "expected key = value")
            continue
        key_raw, val_raw = line.split("=", 1)
        key = key_raw.strip()
        if not key or any(c in key for c in ' \t"\'[]'):
            parser.err(lineno, f"invalid key {key!r}")
            continue
        scope = keys_by_scope.setdefault(id(current), set())
        if key in scope:
            parser.err(lineno, f"duplicate key {key!r} in this section")
            continue
        scope.add(key)
        current[key] = parser.parse_value(val_raw, lineno)

    errors = parser.errors

    # Defaults + required + validation along schema paths.
    for path, rules in schema.items():
        missing = True
        cur = data
        parts = path.split(".")
        for p in parts[:-1]:
            if isinstance(cur, dict) and p in cur and isinstance(cur[p], dict):
                cur = cur[p]
            else:
                break
        else:
            if parts[-1] in cur:
                missing = False
                value = cur[parts[-1]]
        if missing:
            if "default" in rules:
                node = data
                for p in parts[:-1]:
                    if p not in node or not isinstance(node[p], dict):
                        node[p] = {}
                    node = node[p]
                node[parts[-1]] = rules["default"]
                missing = False
            elif rules.get("required", False):
                errors.append(f"missing required key {path!r}")
                continue
        if missing:
            continue
        value = node_get(data, path)
        expected = rules.get("type")
        if expected is not None and not _type_ok(value, expected):
            errors.append(f"{path!r}: expected type {expected}, got {type(value).__name__}")
            continue
        if "min" in rules or "max" in rules:
            lo, hi = rules.get("min"), rules.get("max")
            measure = value if isinstance(value, (int, float)) and not isinstance(value, bool) else (
                len(value) if isinstance(value, (str, list)) else None
            )
            if measure is not None:
                if lo is not None and measure < lo:
                    errors.append(f"{path!r}: value {measure!r} below min {lo!r}")
                if hi is not None and measure > hi:
                    errors.append(f"{path!r}: value {measure!r} above max {hi!r}")
        if "choices" in rules:
            try:
                allowed = set(rules["choices"])
                ok = value in allowed
            except TypeError:
                ok = value in rules["choices"]
            if not ok:
                errors.append(f"{path!r}: value {value!r} not in choices")

    leaves = _flatten_leaves(data)
    unknown = sorted(p for p in leaves if p not in schema)

    return {
        "valid": len(errors) == 0,
        "data": data,
        "errors": errors,
        "unknown_keys": unknown,
    }


def node_get(data, path):
    cur = data
    for p in path.split("."):
        cur = cur[p]
    return cur

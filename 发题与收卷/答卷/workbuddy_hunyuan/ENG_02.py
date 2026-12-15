import re


_INT_RE = re.compile(r"^[+-]?[0-9][0-9_]*$")
_FLOAT_RE = re.compile(r"^[+-]?(?:[0-9][0-9_]*\.[0-9_]*|\.[0-9][0-9_]*)$")
_SEG_RE = re.compile(r"^[A-Za-z0-9_-]+$")


class _ValueParser:
    def __init__(self, text: str):
        self.s = text
        self.i = 0
        self.error = None

    def _fail(self, msg: str):
        if self.error is None:
            self.error = msg

    def _ws(self):
        while self.i < len(self.s) and self.s[self.i] in " \t":
            self.i += 1

    def _basic(self):
        self.i += 1
        buf = []
        mp = {'"': '"', "\\": "\\", "n": "\n", "t": "\t"}
        while self.i < len(self.s):
            c = self.s[self.i]
            if c == '"':
                self.i += 1
                return "".join(buf)
            if c == "\\":
                if self.i + 1 >= len(self.s) or self.s[self.i + 1] not in mp:
                    self._fail("invalid escape sequence")
                    return None
                buf.append(mp[self.s[self.i + 1]])
                self.i += 2
                continue
            buf.append(c)
            self.i += 1
        self._fail("unterminated quoted string")
        return None

    def _literal(self):
        self.i += 1
        j = self.s.find("'", self.i)
        if j < 0:
            self._fail("unterminated literal string")
            self.i = len(self.s)
            return None
        out = self.s[self.i:j]
        self.i = j + 1
        return out

    def _array(self):
        self.i += 1
        items = []
        while True:
            self._ws()
            if self.i >= len(self.s):
                self._fail("unbalanced bracket")
                return items
            if self.s[self.i] == "]":
                self.i += 1
                return items
            v = self._value()
            if self.error:
                return items
            items.append(v)
            self._ws()
            if self.i >= len(self.s):
                self._fail("unbalanced bracket")
                return items
            c = self.s[self.i]
            if c == ",":
                self.i += 1
                continue
            if c == "]":
                self.i += 1
                return items
            self._fail("expected ',' or ']'")
            return items

    def _value(self):
        self._ws()
        if self.i >= len(self.s):
            self._fail("missing value")
            return None
        c = self.s[self.i]
        if c == '"':
            return self._basic()
        if c == "'":
            return self._literal()
        if c == "[":
            return self._array()
        j = self.i
        while j < len(self.s) and self.s[j] not in ",] \t#":
            j += 1
        tok = self.s[self.i:j]
        self.i = j
        if tok == "true":
            return True
        if tok == "false":
            return False
        if _INT_RE.match(tok):
            return int(tok.replace("_", ""))
        if _FLOAT_RE.match(tok):
            return float(tok.replace("_", ""))
        self._fail("invalid value: " + (tok or "<empty>"))
        return None

    def parse(self):
        v = self._value()
        self._ws()
        if self.error is None and self.i != len(self.s):
            self._fail("unbalanced bracket or trailing characters")
        return v


def _strip_comment(line: str) -> str:
    quote = None
    i = 0
    while i < len(line):
        c = line[i]
        if quote == '"':
            if c == "\\":
                i += 2
                continue
            if c == '"':
                quote = None
        elif quote == "'":
            if c == "'":
                quote = None
        else:
            if c in ('"', "'"):
                quote = c
            elif c == "#":
                return line[:i]
        i += 1
    return line


def _get_path(data: dict, parts: list[str]):
    cur = data
    for p in parts[:-1]:
        if not isinstance(cur, dict) or p not in cur or not isinstance(cur[p], dict):
            return False, None
        cur = cur[p]
    last = parts[-1]
    if isinstance(cur, dict) and last in cur:
        return True, cur[last]
    return False, None


def _set_path(data: dict, parts: list[str], value) -> None:
    cur = data
    for p in parts[:-1]:
        nxt = cur.get(p)
        if not isinstance(nxt, dict):
            nxt = {}
            cur[p] = nxt
        cur = nxt
    cur[parts[-1]] = value


def _leaf_paths(data: dict, prefix=""):
    for k, v in data.items():
        path = prefix + "." + k if prefix else k
        if isinstance(v, dict):
            yield from _leaf_paths(v, path)
        else:
            yield path


def validate_toml_schema(config_text: str, schema: dict[str, dict]) -> dict:
    data: dict = {}
    errors: list[str] = []
    sections: set[tuple] = set()
    current = data

    for lineno, raw in enumerate(config_text.splitlines(), 1):
        line = _strip_comment(raw).strip()
        if not line:
            continue
        if line.startswith("["):
            if not line.endswith("]"):
                errors.append(f"line {lineno}: unbalanced section header")
                continue
            inner = line[1:-1].strip()
            parts = [p.strip() for p in inner.split(".")]
            if any(not _SEG_RE.match(p) for p in parts):
                errors.append(f"line {lineno}: invalid section name")
                continue
            path = tuple(parts)
            if path in sections:
                errors.append(f"line {lineno}: duplicate section")
            sections.add(path)
            cur = data
            bad = False
            for p in path:
                if p in cur and not isinstance(cur[p], dict):
                    errors.append(f"line {lineno}: section conflicts with scalar key")
                    bad = True
                    break
                cur = cur.setdefault(p, {})
            if not bad:
                current = cur
            continue
        if "=" not in line:
            errors.append(f"line {lineno}: expected key = value")
            continue
        key, raw_val = line.split("=", 1)
        key = key.strip()
        if not key:
            errors.append(f"line {lineno}: empty key")
            continue
        if key in current:
            errors.append(f"line {lineno}: duplicate key")
            continue
        parser = _ValueParser(raw_val.strip())
        val = parser.parse()
        if parser.error:
            errors.append(f"line {lineno}: {parser.error}")
            continue
        current[key] = val

    for spath, rule in (schema or {}).items():
        parts = spath.split(".")
        exists, val = _get_path(data, parts)
        if not exists:
            if "default" in rule:
                val = rule["default"]
                _set_path(data, parts, val)
            elif rule.get("required", False):
                errors.append(f"schema {spath}: missing required key")
                continue
            else:
                continue
        typ = rule.get("type")
        if typ:
            if typ == "str":
                ok = isinstance(val, str)
            elif typ == "int":
                ok = isinstance(val, int) and not isinstance(val, bool)
            elif typ == "float":
                ok = isinstance(val, float)
            elif typ == "bool":
                ok = isinstance(val, bool)
            elif typ == "list":
                ok = isinstance(val, list)
            else:
                ok = True
            if not ok:
                errors.append(f"schema {spath}: expected {typ}")
                continue
        if "choices" in rule and val not in rule["choices"]:
            errors.append(f"schema {spath}: value not in choices")
        if "min" in rule or "max" in rule:
            if isinstance(val, (int, float)) and not isinstance(val, bool):
                metric = val
            elif isinstance(val, (str, list)):
                metric = len(val)
            else:
                metric = None
            if metric is not None:
                if "min" in rule and metric < rule["min"]:
                    errors.append(f"schema {spath}: below minimum")
                if "max" in rule and metric > rule["max"]:
                    errors.append(f"schema {spath}: above maximum")

    unknown = sorted(p for p in _leaf_paths(data) if p not in (schema or {}))
    return {"valid": len(errors) == 0, "data": data, "errors": errors, "unknown_keys": unknown}

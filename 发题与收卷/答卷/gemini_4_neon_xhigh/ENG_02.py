import re

_INT_RE = re.compile(r"^[+-]?(?:0|[1-9](?:_?[0-9])*)$")
_FLOAT_RE = re.compile(r"^[+-]?(?:[0-9](?:_?[0-9])*\.[0-9](?:_?[0-9])*)$")
_KEY_RE = re.compile(r"^[A-Za-z0-9_-]+$")


def validate_toml_schema(config_text: str, schema: dict[str, dict]) -> dict:
    errors: list[str] = []
    data: dict = {}
    declared_sections: set[tuple[str, ...]] = set()
    cur_section: dict = data

    def strip_comment(line: str) -> str:
        in_dq = False
        in_sq = False
        esc = False
        for i, ch in enumerate(line):
            if in_dq:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    in_dq = False
            elif in_sq:
                if ch == "'":
                    in_sq = False
            else:
                if ch == '"':
                    in_dq = True
                elif ch == "'":
                    in_sq = True
                elif ch == "#":
                    return line[:i]
        return line

    def parse_value(s: str, lineno: int):
        s = s.strip()
        if not s:
            raise ValueError(f"Line {lineno}: empty value")
        if s.startswith('"'):
            out = []
            i = 1
            while i < len(s):
                ch = s[i]
                if ch == "\\":
                    i += 1
                    if i >= len(s):
                        raise ValueError(f"Line {lineno}: unclosed string")
                    esc_ch = s[i]
                    if esc_ch == "n":
                        out.append("\n")
                    elif esc_ch == "t":
                        out.append("\t")
                    elif esc_ch in ('"', "\\"):
                        out.append(esc_ch)
                    else:
                        raise ValueError(f"Line {lineno}: invalid escape \\{esc_ch}")
                elif ch == '"':
                    if s[i + 1 :].strip():
                        raise ValueError(f"Line {lineno}: trailing chars after string")
                    return "".join(out)
                else:
                    out.append(ch)
                i += 1
            raise ValueError(f"Line {lineno}: unclosed double-quoted string")
        if s.startswith("'"):
            end = s.find("'", 1)
            if end == -1 or s[end + 1 :].strip():
                raise ValueError(f"Line {lineno}: unclosed single-quoted string")
            return s[1:end]
        if s == "true":
            return True
        if s == "false":
            return False
        if s.startswith("["):
            if not s.endswith("]"):
                raise ValueError(f"Line {lineno}: unclosed array")
            inner = s[1:-1].strip()
            if not inner:
                return []
            items = []
            buf = []
            depth = 0
            in_dq = False
            in_sq = False
            esc = False
            for ch in inner:
                if in_dq:
                    buf.append(ch)
                    if esc:
                        esc = False
                    elif ch == "\\":
                        esc = True
                    elif ch == '"':
                        in_dq = False
                elif in_sq:
                    buf.append(ch)
                    if ch == "'":
                        in_sq = False
                else:
                    if ch == '"':
                        in_dq = True
                        buf.append(ch)
                    elif ch == "'":
                        in_sq = True
                        buf.append(ch)
                    elif ch == "[":
                        depth += 1
                        buf.append(ch)
                    elif ch == "]":
                        depth -= 1
                        if depth < 0:
                            raise ValueError(f"Line {lineno}: unbalanced bracket")
                        buf.append(ch)
                    elif ch == "," and depth == 0:
                        items.append("".join(buf).strip())
                        buf = []
                    else:
                        buf.append(ch)
            if depth != 0 or in_dq or in_sq:
                raise ValueError(f"Line {lineno}: unbalanced array")
            tail = "".join(buf).strip()
            if tail:
                items.append(tail)
            return [parse_value(it, lineno) for it in items]
        if _INT_RE.match(s):
            return int(s.replace("_", ""))
        if _FLOAT_RE.match(s):
            return float(s.replace("_", ""))
        raise ValueError(f"Line {lineno}: invalid value {s!r}")

    for lineno, raw in enumerate(config_text.splitlines(), 1):
        line = strip_comment(raw).strip()
        if not line:
            continue
        if line.startswith("["):
            if not line.endswith("]"):
                errors.append(f"Line {lineno}: unclosed section header")
                continue
            sec_str = line[1:-1].strip()
            parts = [p.strip() for p in sec_str.split(".")]
            if not parts or any(not p or not _KEY_RE.match(p) for p in parts):
                errors.append(f"Line {lineno}: invalid section header")
                continue
            sec_tuple = tuple(parts)
            if sec_tuple in declared_sections:
                errors.append(f"Line {lineno}: duplicate section {sec_str}")
                continue
            node = data
            ok = True
            for p in parts:
                if p not in node:
                    node[p] = {}
                elif not isinstance(node[p], dict):
                    errors.append(f"Line {lineno}: section conflicts with scalar key {p}")
                    ok = False
                    break
                node = node[p]
            if ok:
                declared_sections.add(sec_tuple)
                cur_section = node
        else:
            if "=" not in line:
                errors.append(f"Line {lineno}: missing '='")
                continue
            k_raw, v_raw = line.split("=", 1)
            key = k_raw.strip()
            if not _KEY_RE.match(key):
                errors.append(f"Line {lineno}: invalid key {key!r}")
                continue
            if key in cur_section:
                errors.append(f"Line {lineno}: duplicate key {key!r}")
                continue
            try:
                cur_section[key] = parse_value(v_raw, lineno)
            except ValueError as exc:
                errors.append(str(exc))

    def get_path(path: str):
        parts = path.split(".")
        node = data
        for p in parts:
            if not isinstance(node, dict) or p not in node:
                return False, None
            node = node[p]
        return True, node

    def set_path(path: str, val) -> None:
        parts = path.split(".")
        node = data
        for p in parts[:-1]:
            if p not in node or not isinstance(node[p], dict):
                node[p] = {}
            node = node[p]
        node[parts[-1]] = val

    type_map = {"str": str, "int": int, "float": float, "bool": bool, "list": list}
    for path, rules in schema.items():
        found, val = get_path(path)
        if not found:
            if "default" in rules:
                val = rules["default"]
                set_path(path, val)
            elif rules.get("required", False):
                errors.append(f"Missing required key: {path}")
                continue
            else:
                continue
        t_name = rules.get("type")
        if t_name:
            if t_name == "int":
                ok_type = isinstance(val, int) and not isinstance(val, bool)
            elif t_name == "float":
                ok_type = isinstance(val, (int, float)) and not isinstance(val, bool)
            else:
                ok_type = isinstance(val, type_map[t_name])
            if not ok_type:
                errors.append(f"Type mismatch for {path}: expected {t_name}")
                continue
        if "min" in rules:
            mn = rules["min"]
            metric = len(val) if isinstance(val, (str, list)) else val
            if metric < mn:
                errors.append(f"Value below min for {path}")
        if "max" in rules:
            mx = rules["max"]
            metric = len(val) if isinstance(val, (str, list)) else val
            if metric > mx:
                errors.append(f"Value above max for {path}")
        if "choices" in rules and val not in rules["choices"]:
            errors.append(f"Value not in choices for {path}")

    unknown_keys: list[str] = []

    def collect_leaves(node: dict, prefix: str) -> None:
        for k, v in node.items():
            full = f"{prefix}.{k}" if prefix else k
            if isinstance(v, dict):
                collect_leaves(v, full)
            elif full not in schema:
                unknown_keys.append(full)

    collect_leaves(data, "")
    unknown_keys.sort()

    return {
        "valid": len(errors) == 0,
        "data": data,
        "errors": errors,
        "unknown_keys": unknown_keys,
    }

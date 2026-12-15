import copy
import re


_MISSING = object()
_INTERP = re.compile(r"\{\{(.*?)\}\}", re.S)


def resolve_template_graph(variables: dict[str, object], max_depth: int = 32) -> dict:
    errors: list[str] = []

    class Engine:
        def __init__(self):
            self.raw = variables
            self.cache: dict[tuple, object] = {}
            self.active: set[tuple] = set()

        def raw_at(self, path):
            cur = self.raw
            for p in path:
                if isinstance(cur, dict):
                    if p not in cur:
                        return False, None
                    cur = cur[p]
                elif isinstance(cur, list):
                    try:
                        i = int(p)
                    except (TypeError, ValueError):
                        return False, None
                    if i < 0 or i >= len(cur):
                        return False, None
                    cur = cur[i]
                else:
                    return False, None
            return True, cur

        def resolve_path(self, path, depth):
            key = tuple(str(p) for p in path)
            if key in self.cache:
                return self.cache[key]
            if depth > max_depth:
                errors.append("max_depth exceeded at " + ".".join(key))
                return None
            if key in self.active:
                errors.append("cyclic dependency at " + ".".join(key))
                return None
            ok, node = self.raw_at(path)
            if not ok:
                return _MISSING
            self.active.add(key)
            val = self.resolve_node(node, depth + 1)
            self.active.discard(key)
            self.cache[key] = val
            return val

        def resolve_node(self, node, depth):
            if isinstance(node, dict):
                return {k: self.resolve_node(v, depth) for k, v in node.items()}
            if isinstance(node, list):
                return [self.resolve_node(v, depth) for v in node]
            if isinstance(node, str):
                return self.eval_string(node, depth)
            return copy.deepcopy(node)

        def arg_value(self, raw):
            if raw is None:
                return ""
            s = raw.strip()
            if len(s) >= 2 and s[0] == s[-1] and s[0] in ('"', "'"):
                return s[1:-1]
            return s

        def apply_filters(self, expr, val, depth):
            parts = re.split(r'\|(?=(?:[^"]*"[^"]*")*[^"]*$)', expr)
            path = parts[0].strip()
            filters = [p.strip() for p in parts[1:]]
            has_default = any(f.startswith("default(") for f in filters)
            if path:
                got = self.resolve_path(path.split("."), depth + 1)
                if got is _MISSING or got is None:
                    if not has_default and got is _MISSING:
                        errors.append("unknown variable path: " + path)
                    val = None
                else:
                    val = got
            else:
                val = None
            for f in filters:
                m = re.fullmatch(r"([A-Za-z_][A-Za-z0-9_]*)(?:\((.*)\))?", f, re.S)
                if not m:
                    errors.append("invalid filter: " + f)
                    continue
                name, arg = m.group(1), m.group(2)
                if name in ("upper", "lower", "trim"):
                    s = "" if val is None else str(val)
                    val = s.upper() if name == "upper" else (s.lower() if name == "lower" else s.strip())
                elif name == "int":
                    try:
                        val = int(val)
                    except (TypeError, ValueError):
                        errors.append("int filter failed: " + f)
                        val = None
                elif name == "quote":
                    val = '"' + ("" if val is None else str(val)).replace('"', '\\"') + '"'
                elif name == "join":
                    sep = self.arg_value(arg)
                    val = sep.join(str(x) for x in val) if isinstance(val, (list, tuple)) else ""
                elif name == "default":
                    if val is None or val == "":
                        val = self.arg_value(arg)
                else:
                    errors.append("invalid filter: " + name)
            return copy.deepcopy(val)

        def eval_string(self, text, depth):
            had_escape = "\\{{" in text
            work = text.replace("\\{{", "\x01")
            full = re.fullmatch(r"\{\{(.*?)\}\}", work, re.S)
            if full and not had_escape:
                return self.apply_filters(full.group(1), None, depth)
            out = []
            last = 0
            for m in _INTERP.finditer(work):
                out.append(work[last:m.start()])
                val = self.apply_filters(m.group(1), None, depth)
                out.append("" if val is None else str(val))
                last = m.end()
            out.append(work[last:])
            rest = "".join(out)
            if "{{" in rest.replace("\x01", ""):
                errors.append("unclosed {{ in template: " + text)
            return rest.replace("\x01", "{{")

    engine = Engine()
    resolved = {k: engine.resolve_path([k], 1) for k in variables}
    return {"ok": len(errors) == 0, "resolved": resolved, "errors": errors}

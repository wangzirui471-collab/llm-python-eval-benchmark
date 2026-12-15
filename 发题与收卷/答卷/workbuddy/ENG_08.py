import copy
import re


class _Resolver:
    def __init__(self, variables, max_depth):
        self.variables = variables
        self.max_depth = max_depth
        self.errors = []
        self.cache = {}
        self.stack = []

    def resolve(self):
        result = {}
        for k in self.variables:
            result[k] = self._value(self.variables[k], depth=0, path=k)
        return result

    def _value(self, v, depth, path):
        if depth > self.max_depth:
            self.errors.append(f"max_depth exceeded at {path}")
            return v
        if isinstance(v, dict):
            return {k: self._value(vv, depth + 1, f"{path}.{k}") for k, vv in v.items()}
        if isinstance(v, list):
            return [self._value(vv, depth + 1, f"{path}.{i}") for i, vv in enumerate(v)]
        if isinstance(v, str):
            return self._string(v, depth, path)
        return copy.deepcopy(v)

    # ---- string interpolation ----
    def _string(self, text, depth, path):
        # Protect escaped \{{ by replacing with a sentinel before scanning.
        sentinel = "\x00ESC_OPEN\x00"
        protected = text.replace("\\{{", sentinel)
        if "{{" not in protected:
            return protected.replace(sentinel, "{{")

        # Whole-string single interpolation? then preserve type.
        m = re.fullmatch(r"\s*\{\{(.*?)\}\}\s*", protected, flags=re.DOTALL)
        if m:
            expr = m.group(1)
            ok, value, _ = self._expr(expr, depth, path)
            if not ok:
                return ""
            if value is None:
                return None
            return copy.deepcopy(value)

        # Mixed / multiple interpolation -> string concatenation.
        out = []
        pos = 0
        while True:
            start = protected.find("{{", pos)
            if start == -1:
                out.append(protected[pos:])
                break
            out.append(protected[pos:start])
            end = protected.find("}}", start + 2)
            if end == -1:
                self.errors.append(f"unclosed interpolation at {path}")
                out.append(protected[start:])
                break
            expr = protected[start + 2:end]
            ok, value, _ = self._expr(expr, depth, path)
            if ok:
                out.append("" if value is None else str(value))
            pos = end + 2
        return "".join(out).replace(sentinel, "{{")

    def _expr(self, expr, depth, path):
        # Split path and filters (filters are separated by top-level '|').
        segments = self._split_filters(expr)
        ref = segments[0].strip()
        filters = segments[1:]
        # Resolve the reference path.
        found, value = self._lookup(ref, depth + 1, path)
        has_default = any(f.strip().startswith("default(") for f in filters)
        if not found:
            if has_default:
                value = None
            else:
                self.errors.append(f"unknown variable path {ref!r} at {path}")
                return False, None, filters
        for f in filters:
            ok, value = self._apply_filter(f.strip(), value, path)
            if not ok:
                return False, value, filters
        return True, value, filters

    def _split_filters(self, expr):
        parts = []
        cur = []
        quote = None
        depth_paren = 0
        for ch in expr:
            if quote:
                cur.append(ch)
                if ch == quote:
                    quote = None
                continue
            if ch in ('"', "'"):
                quote = ch
                cur.append(ch)
            elif ch == "(":
                depth_paren += 1
                cur.append(ch)
            elif ch == ")":
                depth_paren -= 1
                cur.append(ch)
            elif ch == "|" and depth_paren == 0:
                parts.append("".join(cur))
                cur = []
            else:
                cur.append(ch)
        parts.append("".join(cur))
        return parts

    def _lookup(self, ref, depth, path):
        if not ref:
            return False, None
        if ref in self.stack:
            self.errors.append(f"circular reference {ref!r} at {path}")
            return False, None
        if ref in self.cache:
            return True, self.cache[ref]
        parts = ref.split(".")
        cur = self.variables
        for p in parts:
            p = p.strip()
            if not p:
                return False, None
            if isinstance(cur, dict):
                if p not in cur:
                    return False, None
                cur = cur[p]
            elif isinstance(cur, list):
                if not p.isdigit():
                    return False, None
                i = int(p)
                if i < 0 or i >= len(cur):
                    return False, None
                cur = cur[i]
            else:
                return False, None
        # Resolve referenced node recursively (with cycle guard).
        self.stack.append(ref)
        resolved = self._value(cur, depth, path)
        self.stack.pop()
        self.cache[ref] = resolved
        return True, resolved

    def _apply_filter(self, ftext, value, path):
        m = re.match(r"([A-Za-z_]+)\s*(?:\((.*)\))?$", ftext, flags=re.DOTALL)
        if not m:
            self.errors.append(f"invalid filter {ftext!r} at {path}")
            return False, value
        name, arg = m.group(1).strip(), m.group(2)
        if name == "upper":
            return True, str(value).upper()
        if name == "lower":
            return True, str(value).lower()
        if name == "trim":
            return True, str(value).strip()
        if name == "int":
            try:
                return True, int(value)
            except (TypeError, ValueError):
                self.errors.append(f"int filter failed at {path}")
                return False, value
        if name == "quote":
            return True, '"' + str(value).replace('"', '\\"') + '"'
        if name == "join":
            sep = self._filter_arg(arg, "", path)
            if not isinstance(value, list):
                self.errors.append(f"join filter requires list at {path}")
                return False, value
            return True, sep.join(str(x) for x in value)
        if name == "default":
            fallback = self._filter_arg(arg, "", path)
            if value is None or value == "":
                return True, fallback
            return True, value
        self.errors.append(f"unknown filter {name!r} at {path}")
        return False, value

    def _filter_arg(self, arg, default, path):
        if arg is None:
            return default
        a = arg.strip()
        if len(a) >= 2 and a[0] in ('"', "'") and a[-1] == a[0]:
            return a[1:-1]
        return a


def resolve_template_graph(variables: dict[str, object], max_depth: int = 32) -> dict:
    resolver = _Resolver(variables, max_depth)
    resolved = resolver.resolve()
    return {
        "ok": len(resolver.errors) == 0,
        "resolved": resolved,
        "errors": resolver.errors,
    }

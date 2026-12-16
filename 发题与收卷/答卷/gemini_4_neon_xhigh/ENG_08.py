import copy
import re

_FILTER_RE = re.compile(r'^([A-Za-z_][A-Za-z0-9_]*)(?:\(\s*(?:"([^"]*)"|\'([^\']*)\')\s*\))?$')


def resolve_template_graph(variables: dict[str, object], max_depth: int = 32) -> dict:
    root = copy.deepcopy(variables)
    errors: list[str] = []
    cache: dict[tuple, object] = {}
    visiting: set[tuple] = set()

    def parse_expr(expr: str) -> tuple[str, list[tuple[str, str | None]]]:
        parts = []
        buf = []
        in_q = None
        for ch in expr:
            if in_q:
                buf.append(ch)
                if ch == in_q:
                    in_q = None
            else:
                if ch in ('"', "'"):
                    in_q = ch
                    buf.append(ch)
                elif ch == "|":
                    parts.append("".join(buf).strip())
                    buf = []
                else:
                    buf.append(ch)
        parts.append("".join(buf).strip())
        path_str = parts[0]
        filters = []
        for f_raw in parts[1:]:
            m = _FILTER_RE.match(f_raw)
            if not m:
                raise ValueError(f"Invalid filter: {f_raw}")
            fname = m.group(1)
            farg = m.group(2) if m.group(2) is not None else m.group(3)
            filters.append((fname, farg))
        return path_str, filters

    def apply_filters(val, missing: bool, filters: list[tuple[str, str | None]], path_str: str):
        cur = val
        is_missing = missing
        for fname, farg in filters:
            if fname == "default":
                if is_missing or cur is None or cur == "":
                    cur = farg if farg is not None else ""
                    is_missing = False
            else:
                if is_missing:
                    raise KeyError(f"Missing path: {path_str}")
                if fname == "upper":
                    cur = str(cur).upper()
                elif fname == "lower":
                    cur = str(cur).lower()
                elif fname == "trim":
                    cur = str(cur).strip()
                elif fname == "int":
                    cur = int(cur)
                elif fname == "quote":
                    escaped = str(cur).replace('"', '\\"')
                    cur = f'"{escaped}"'
                elif fname == "join":
                    if not isinstance(cur, list):
                        raise ValueError("join requires list")
                    sep = farg if farg is not None else ""
                    cur = sep.join(str(x) for x in cur)
                else:
                    raise ValueError(f"Unknown filter: {fname}")
        if is_missing:
            raise KeyError(f"Missing path: {path_str}")
        return cur

    def lookup_and_eval(path_str: str, depth: int):
        parts = path_str.split(".")
        key_tuple: list = []
        node = root
        for p in parts:
            if isinstance(node, dict) and p in node:
                key_tuple.append(p)
                node = node[p]
            elif isinstance(node, list) and p.isdigit() and int(p) < len(node):
                idx = int(p)
                key_tuple.append(idx)
                node = node[idx]
            else:
                return True, None
        kt = tuple(key_tuple)
        val = eval_node(kt, node, depth + 1)
        return False, val

    def eval_string(s: str, depth: int):
        if depth > max_depth:
            raise RecursionError("Max depth exceeded")
        # Tokenize literal vs {{ expr }}
        tokens: list[tuple[str, str]] = []
        i = 0
        n = len(s)
        lit = []
        while i < n:
            if s[i : i + 3] == "\\{{":
                lit.append("{{")
                i += 3
            elif s[i : i + 2] == "{{":
                if lit:
                    tokens.append(("LIT", "".join(lit)))
                    lit = []
                end = s.find("}}", i + 2)
                if end == -1:
                    raise ValueError("Unclosed '{{'")
                tokens.append(("EXPR", s[i + 2 : end].strip()))
                i = end + 2
            else:
                lit.append(s[i])
                i += 1
        if lit:
            tokens.append(("LIT", "".join(lit)))

        if len(tokens) == 1 and tokens[0][0] == "EXPR":
            path_str, filters = parse_expr(tokens[0][1])
            missing, val = lookup_and_eval(path_str, depth)
            res = apply_filters(val, missing, filters, path_str)
            return copy.deepcopy(res)

        out = []
        for kind, content in tokens:
            if kind == "LIT":
                out.append(content)
            else:
                path_str, filters = parse_expr(content)
                missing, val = lookup_and_eval(path_str, depth)
                res = apply_filters(val, missing, filters, path_str)
                out.append("" if res is None else str(res))
        return "".join(out)

    def eval_node(path_key: tuple, node, depth: int):
        if depth > max_depth:
            raise RecursionError("Max depth exceeded")
        if path_key in cache:
            return cache[path_key]
        if path_key in visiting:
            raise ValueError(f"Cycle detected at {'.'.join(map(str, path_key))}")
        visiting.add(path_key)
        try:
            if isinstance(node, str):
                res = eval_string(node, depth)
            elif isinstance(node, dict):
                res = {k: eval_node(path_key + (k,), v, depth + 1) for k, v in node.items()}
            elif isinstance(node, list):
                res = [eval_node(path_key + (idx,), v, depth + 1) for idx, v in enumerate(node)]
            else:
                res = node
            cache[path_key] = res
            return res
        finally:
            visiting.discard(path_key)

    resolved: dict = {}
    for k, v in root.items():
        try:
            resolved[k] = eval_node((k,), v, 0)
        except Exception as exc:
            errors.append(f"{k}: {exc}")
            resolved[k] = v

    return {"ok": len(errors) == 0, "resolved": resolved, "errors": errors}

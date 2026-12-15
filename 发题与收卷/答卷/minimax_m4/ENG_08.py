import copy


class _Missing(Exception):
    pass


class _Fail(Exception):
    def __init__(self, msg):
        super().__init__(msg)
        self.msg = msg


class _Cycle(Exception):
    def __init__(self, msg):
        super().__init__(msg)
        self.msg = msg


def _scan(s: str):
    segs = []
    buf = []
    i = 0
    n = len(s)
    while i < n:
        if s[i] == "\\" and i + 2 < n and s[i + 1] == "{" and s[i + 2] == "{":
            buf.append("{{")
            i += 3
            continue
        if s[i] == "{" and i + 1 < n and s[i + 1] == "{":
            j = s.find("}}", i + 2)
            if j == -1:
                raise _Fail("未闭合的 {{ ：" + s)
            if buf:
                segs.append(("lit", "".join(buf)))
                buf = []
            segs.append(("expr", s[i + 2:j]))
            i = j + 2
            continue
        buf.append(s[i])
        i += 1
    if buf:
        segs.append(("lit", "".join(buf)))
    return segs


def _split_filters(expr: str):
    parts = []
    buf = []
    q = None
    for c in expr:
        if q:
            if c == q:
                q = None
            buf.append(c)
        elif c in ('"', "'"):
            q = c
            buf.append(c)
        elif c == "|":
            parts.append("".join(buf))
            buf = []
        else:
            buf.append(c)
    parts.append("".join(buf))
    return parts


def _parse_filter(f: str):
    if "(" in f:
        name = f[:f.index("(")].strip()
        rest = f[f.index("(") + 1:]
        if not rest.rstrip().endswith(")"):
            raise _Fail("过滤器参数括号未闭合：" + f)
        arg = rest.rstrip()[:-1].strip()
        if len(arg) >= 2 and arg[0] == arg[-1] and arg[0] in ('"', "'"):
            arg = arg[1:-1]
        return name, arg
    return f.strip(), None


def resolve_template_graph(variables: dict[str, object], max_depth: int = 32) -> dict:
    raw = copy.deepcopy(variables)
    errors: list[str] = []
    memo = {}
    stack = []

    def nav(node, segs):
        cur = node
        for seg in segs:
            if isinstance(cur, dict):
                if seg in cur:
                    cur = cur[seg]
                else:
                    raise _Missing()
            elif isinstance(cur, list):
                if seg.isdigit():
                    idx = int(seg)
                    if 0 <= idx < len(cur):
                        cur = cur[idx]
                    else:
                        raise _Missing()
                else:
                    raise _Missing()
            else:
                raise _Missing()
        return cur

    def resolve_path(segs, depth):
        key = tuple(segs)
        if key in memo:
            return memo[key]
        if key in stack:
            chain = [".".join(p) if p else "<root>" for p in stack]
            chain.append(".".join(key) if key else "<root>")
            raise _Cycle("检测到循环依赖：" + " -> ".join(chain))
        if depth > max_depth:
            raise _Fail("超出最大递归深度 %d" % max_depth)
        node = nav(raw, segs)
        stack.append(key)
        try:
            val = resolve_node(node, list(segs), depth)
        finally:
            stack.pop()
        memo[key] = val
        return val

    def resolve_node(node, path, depth):
        if isinstance(node, dict):
            return {k: resolve_node(v, path + [k], depth) for k, v in node.items()}
        if isinstance(node, list):
            return [resolve_node(v, path + [str(i)], depth) for i, v in enumerate(node)]
        if isinstance(node, str):
            return resolve_string(node, depth)
        return node

    def apply_filter(name, arg, val, st):
        if name == "upper":
            return str(val).upper()
        if name == "lower":
            return str(val).lower()
        if name == "trim":
            return str(val).strip()
        if name == "int":
            try:
                return int(val)
            except (TypeError, ValueError):
                raise _Fail("int 过滤器无法转换：%r" % (val,))
        if name == "quote":
            return '"' + str(val).replace('"', '\\"') + '"'
        if name == "join":
            if not isinstance(val, list):
                raise _Fail("join 过滤器要求列表，实际为 %s" % type(val).__name__)
            sep = "" if arg is None else arg
            return sep.join(str(x) for x in val)
        if name == "default":
            if st["missing"] or val is None or val == "":
                return "" if arg is None else arg
            return val
        raise _Fail("未知过滤器：" + name)

    def eval_expr(expr, depth):
        parts = _split_filters(expr)
        path_str = parts[0].strip()
        flts = [p.strip() for p in parts[1:] if p.strip()]
        segs = [x for x in path_str.split(".")] if path_str else []

        parsed = []
        has_default = False
        for f in flts:
            name, arg = _parse_filter(f)
            if name == "default":
                has_default = True
            parsed.append((name, arg))

        st = {"missing": False}
        try:
            val = resolve_path(segs, depth + 1)
        except _Missing:
            if not has_default:
                raise _Fail("未知变量路径：" + path_str)
            val = None
            st["missing"] = True

        for name, arg in parsed:
            val = apply_filter(name, arg, val, st)
        return val

    def resolve_string(s, depth):
        try:
            segs = _scan(s)
        except _Fail as e:
            errors.append(e.msg)
            return s
        if not segs:
            return s
        if len(segs) == 1 and segs[0][0] == "expr":
            try:
                return copy.deepcopy(eval_expr(segs[0][1], depth))
            except (_Fail, _Cycle, _Missing) as e:
                errors.append(getattr(e, "msg", str(e)))
                return s
        out = []
        for kind, text in segs:
            if kind == "lit":
                out.append(text)
            else:
                try:
                    v = eval_expr(text, depth)
                    out.append("" if v is None else str(v))
                except (_Fail, _Cycle, _Missing) as e:
                    errors.append(getattr(e, "msg", str(e)))
        return "".join(out)

    try:
        resolved = resolve_path([], 0)
    except (_Fail, _Cycle, _Missing) as e:
        errors.append(getattr(e, "msg", str(e)))
        resolved = copy.deepcopy(raw)

    if not isinstance(resolved, dict):
        resolved = {}

    return {"ok": len(errors) == 0, "resolved": resolved, "errors": errors}

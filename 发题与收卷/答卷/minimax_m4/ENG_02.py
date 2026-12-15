import re

_BARE = re.compile(r"[A-Za-z0-9_-]+")
_NUM = re.compile(r"[+-]?[0-9][0-9_]*(?:\.[0-9][0-9_]*)?")


class _ParseError(Exception):
    pass


def _skip_ws(s, i):
    n = len(s)
    while i < n and s[i] in " \t":
        i += 1
    return i


def _parse_quoted(s, i):
    ch = s[i]
    n = len(s)
    if ch == '"':
        i += 1
        buf = []
        while True:
            if i >= n:
                raise _ParseError("未闭合的双引号字符串")
            c = s[i]
            if c == "\\":
                if i + 1 >= n:
                    raise _ParseError("未闭合的双引号字符串")
                nx = s[i + 1]
                if nx == "n":
                    buf.append("\n")
                elif nx == "t":
                    buf.append("\t")
                elif nx == '"':
                    buf.append('"')
                elif nx == "\\":
                    buf.append("\\")
                else:
                    raise _ParseError("非法转义序列 \\" + nx)
                i += 2
            elif c == '"':
                i += 1
                break
            else:
                buf.append(c)
                i += 1
        return "".join(buf), i
    j = s.find("'", i + 1)
    if j == -1:
        raise _ParseError("未闭合的单引号字符串")
    return s[i + 1:j], j + 1


def _parse_value(s, i):
    n = len(s)
    i = _skip_ws(s, i)
    if i >= n:
        raise _ParseError("缺少值")
    c = s[i]

    if c == '"' or c == "'":
        return _parse_quoted(s, i)

    if c == "[":
        i += 1
        arr = []
        while True:
            i = _skip_ws(s, i)
            if i >= n:
                raise _ParseError("数组括号未闭合")
            if s[i] == "]":
                i += 1
                break
            v, i = _parse_value(s, i)
            arr.append(v)
            i = _skip_ws(s, i)
            if i >= n:
                raise _ParseError("数组括号未闭合")
            if s[i] == ",":
                i += 1
                continue
            if s[i] == "]":
                i += 1
                break
            raise _ParseError("数组元素之间缺少逗号")
        return arr, i

    m = _NUM.match(s, i)
    if m:
        tok = m.group(0)
        j = m.end()
        if j < n and s[j] not in " \t,]":
            raise _ParseError("非法值 " + s[i:j + 1])
        clean = tok.replace("_", "")
        if "." in clean:
            return float(clean), j
        return int(clean), j

    if s.startswith("true", i):
        j = i + 4
        if j >= n or s[j] in " \t,]":
            return True, j
        raise _ParseError("非法值 " + s[i:j + 1])
    if s.startswith("false", i):
        j = i + 5
        if j >= n or s[j] in " \t,]":
            return False, j
        raise _ParseError("非法值 " + s[i:j + 1])

    raise _ParseError("非法值 " + s[i:i + 12])


def _parse_keypath(s, i):
    segs = []
    n = len(s)
    while True:
        i = _skip_ws(s, i)
        if i < n and (s[i] == '"' or s[i] == "'"):
            seg, i = _parse_quoted(s, i)
            segs.append(seg)
        else:
            m = _BARE.match(s, i)
            if not m:
                raise _ParseError("非法键名")
            segs.append(m.group(0))
            i = m.end()
        i = _skip_ws(s, i)
        if i < n and s[i] == ".":
            i += 1
            continue
        break
    if not segs:
        raise _ParseError("非法键名")
    return segs, i


def _strip_comment(line):
    out = []
    i = 0
    n = len(line)
    while i < n:
        ch = line[i]
        if ch == '"':
            out.append(ch)
            i += 1
            while i < n:
                if line[i] == "\\" and i + 1 < n:
                    out.append(line[i])
                    out.append(line[i + 1])
                    i += 2
                elif line[i] == '"':
                    out.append(line[i])
                    i += 1
                    break
                else:
                    out.append(line[i])
                    i += 1
            continue
        if ch == "'":
            out.append(ch)
            i += 1
            while i < n:
                out.append(line[i])
                if line[i] == "'":
                    i += 1
                    break
                i += 1
            continue
        if ch == "#":
            break
        out.append(ch)
        i += 1
    return "".join(out)


def _walk_create(data, segs, errors, lineno, what):
    node = data
    for seg in segs[:-1]:
        if seg not in node:
            node[seg] = {}
        elif not isinstance(node[seg], dict):
            errors.append(f"第 {lineno} 行：{what} '{seg}' 覆盖了已有的非字典键")
            return None
        node = node[seg]
    return node


def _leaf_paths(data, prefix, out):
    for k, v in data.items():
        p = prefix + [str(k)]
        if isinstance(v, dict):
            _leaf_paths(v, p, out)
        else:
            out.append(".".join(p))


def validate_toml_schema(config_text: str, schema: dict[str, dict]) -> dict:
    data: dict = {}
    errors: list[str] = []
    declared_sections = set()
    cur = data

    for lineno, raw in enumerate(config_text.splitlines(), start=1):
        line = _strip_comment(raw).strip()
        if not line:
            continue

        if line.startswith("["):
            try:
                segs, i = _parse_keypath(line, 1)
                i = _skip_ws(line, i)
                if i >= len(line) or line[i] != "]":
                    raise _ParseError("节头括号未闭合")
                if _skip_ws(line, i + 1) != len(line):
                    raise _ParseError("节头之后存在多余内容")
            except _ParseError as e:
                errors.append(f"第 {lineno} 行：{e.msg}")
                continue

            if any(not s for s in segs):
                errors.append(f"第 {lineno} 行：节名包含空段")
                continue

            key = tuple(segs)
            if key in declared_sections:
                errors.append(f"第 {lineno} 行：重复声明节头 [{'.'.join(segs)}]")
                continue

            node = _walk_create(data, segs, errors, lineno, "节名")
            if node is None:
                continue
            last = segs[-1]
            if last in node and not isinstance(node[last], dict):
                errors.append(f"第 {lineno} 行：节名覆盖了已有的非字典键 '{last}'")
                continue
            if last not in node:
                node[last] = {}
            declared_sections.add(key)
            cur = node[last]
            continue

        try:
            segs, i = _parse_keypath(line, 0)
            i = _skip_ws(line, i)
            if i >= len(line) or line[i] != "=":
                raise _ParseError("缺少 '='")
            val, j = _parse_value(line, i + 1)
            if _skip_ws(line, j) != len(line):
                raise _ParseError("键值对之后存在多余内容")
        except _ParseError as e:
            errors.append(f"第 {lineno} 行：{e.msg}")
            continue

        node = _walk_create(cur, segs, errors, lineno, "键名")
        if node is None:
            continue
        last = segs[-1]
        if last in node:
            errors.append(f"第 {lineno} 行：重复定义键 '{'.'.join(segs)}'")
            continue
        node[last] = val

    # ---------- Schema 校验 ----------
    for path, spec in schema.items():
        segs = path.split(".")
        node = data
        missing = False
        for seg in segs:
            if isinstance(node, dict) and seg in node:
                node = node[seg]
            else:
                missing = True
                break

        if missing:
            if "default" in spec:
                parent = data
                for seg in segs[:-1]:
                    if seg not in parent or not isinstance(parent[seg], dict):
                        parent[seg] = {}
                    parent = parent[seg]
                parent[segs[-1]] = spec["default"]
                node = spec["default"]
            elif spec.get("required", False):
                errors.append(f"缺少必填配置项 '{path}'")
                continue
            else:
                continue

        t = spec.get("type")
        if t is not None:
            ok = True
            if t == "str":
                ok = isinstance(node, str)
            elif t == "int":
                ok = isinstance(node, int) and not isinstance(node, bool)
            elif t == "float":
                ok = isinstance(node, float)
            elif t == "bool":
                ok = isinstance(node, bool)
            elif t == "list":
                ok = isinstance(node, list)
            if not ok:
                errors.append(f"配置项 '{path}' 类型应为 {t}")
                continue

        if "min" in spec or "max" in spec:
            if isinstance(node, (int, float)) and not isinstance(node, bool):
                if "min" in spec and node < spec["min"]:
                    errors.append(f"配置项 '{path}' 小于最小值 {spec['min']}")
                if "max" in spec and node > spec["max"]:
                    errors.append(f"配置项 '{path}' 大于最大值 {spec['max']}")
            elif isinstance(node, (str, list)):
                ln = len(node)
                if "min" in spec and ln < spec["min"]:
                    errors.append(f"配置项 '{path}' 长度小于最小值 {spec['min']}")
                if "max" in spec and ln > spec["max"]:
                    errors.append(f"配置项 '{path}' 长度大于最大值 {spec['max']}")

        if "choices" in spec:
            ch = spec["choices"]
            try:
                allowed = list(ch)
            except TypeError:
                allowed = [ch]
            if node not in allowed:
                errors.append(f"配置项 '{path}' 的值不在允许集合中")

    leaves: list[str] = []
    _leaf_paths(data, [], leaves)
    known = set(schema.keys())
    unknown_keys = sorted(p for p in leaves if p not in known)

    return {
        "valid": len(errors) == 0,
        "data": data,
        "errors": errors,
        "unknown_keys": unknown_keys,
    }

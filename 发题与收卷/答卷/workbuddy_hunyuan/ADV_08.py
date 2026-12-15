def safe_glob_match(pattern: str, text: str) -> bool:
    n = len(pattern)
    i = 0

    def parse_class():
        nonlocal i
        i += 1
        negate = False
        if i < n and pattern[i] == "!":
            negate = True
            i += 1
        items = []
        while True:
            if i >= n:
                raise ValueError("unclosed character class")
            c = pattern[i]
            if c == "]":
                i += 1
                break
            if c == "\\":
                if i + 1 >= n:
                    raise ValueError("dangling escape")
                ch = pattern[i + 1]
                i += 2
            else:
                ch = c
                i += 1
            if i < n and pattern[i] == "-" and i + 1 < n and pattern[i + 1] != "]":
                i += 1
                if pattern[i] == "\\":
                    if i + 1 >= n:
                        raise ValueError("dangling escape")
                    ch2 = pattern[i + 1]
                    i += 2
                else:
                    ch2 = pattern[i]
                    i += 1
                if ord(ch2) < ord(ch):
                    raise ValueError("reverse range")
                items.append((1, ord(ch), ord(ch2)))
            else:
                items.append((0, ord(ch), None))
        if not items:
            raise ValueError("empty character class")
        return ("class", negate, tuple(items))

    def parse_brace():
        nonlocal i
        i += 1
        branches = []
        cur = []
        while True:
            if i >= n:
                raise ValueError("unclosed brace")
            c = pattern[i]
            if c == "}":
                i += 1
                branches.append(("seq", cur))
                break
            if c == ",":
                i += 1
                branches.append(("seq", cur))
                cur = []
                continue
            cur.append(parse_one())
        if len(branches) == 1 and not branches[0][1]:
            raise ValueError("empty braces")
        return ("alt", branches)

    def parse_one():
        nonlocal i
        c = pattern[i]
        if c == "\\":
            if i + 1 >= n:
                raise ValueError("dangling escape")
            ch = pattern[i + 1]
            i += 2
            return ("lit", ch)
        if c == "*":
            i += 1
            return ("star",)
        if c == "?":
            i += 1
            return ("any",)
        if c == "[":
            return parse_class()
        if c == "{":
            return parse_brace()
        if c == "}":
            raise ValueError("unmatched closing brace")
        i += 1
        return ("lit", c)

    top = []
    while i < n:
        top.append(parse_one())
    ast = ("seq", top)

    eps: list[list[int]] = []
    trans: list[list[tuple]] = []

    def new_state() -> int:
        eps.append([])
        trans.append([])
        return len(eps) - 1

    def build(nd):
        t = nd[0]
        if t in ("lit", "any", "star", "class"):
            s = new_state()
            e = new_state()
            if t == "star":
                eps[s].append(e)
                trans[s].append(("any", None, None, s))
            elif t == "lit":
                trans[s].append(("lit", ord(nd[1]), None, e))
            elif t == "any":
                trans[s].append(("any", None, None, e))
            else:
                trans[s].append(("class", nd[1], nd[2], e))
            return s, e
        if t == "seq":
            if not nd[1]:
                s = new_state()
                e = new_state()
                eps[s].append(e)
                return s, e
            s, e = build(nd[1][0])
            for sub in nd[1][1:]:
                s2, e2 = build(sub)
                eps[e].append(s2)
                e = e2
            return s, e
        s = new_state()
        e = new_state()
        for branch in nd[1]:
            bs, be = build(branch)
            eps[s].append(bs)
            eps[be].append(e)
        return s, e

    start, end = build(ast)

    def closure(states):
        seen = set(states)
        stack = list(states)
        while stack:
            u = stack.pop()
            for v in eps[u]:
                if v not in seen:
                    seen.add(v)
                    stack.append(v)
        return seen

    def accept(m, code):
        t = m[0]
        if t == "any":
            return True
        if t == "lit":
            return code == m[1]
        negate, items = m[1], m[2]
        hit = False
        for kind, a, b in items:
            if (a <= code <= b) if kind == 1 else (code == a):
                hit = True
                break
        return (not hit) if negate else hit

    cur = closure([start])
    for ch in text:
        code = ord(ch)
        nxt = set()
        for u in cur:
            for m in trans[u]:
                if accept(m, code):
                    nxt.add(m[3])
        if not nxt:
            return False
        cur = closure(nxt)
    return end in cur

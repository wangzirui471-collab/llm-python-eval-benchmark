class _NFA:
    def __init__(self):
        self.eps = []
        self.trans = []

    def new_state(self):
        self.eps.append([])
        self.trans.append(None)
        return len(self.eps) - 1


def _build(nfa, items):
    start = nfa.new_state()
    cur = start
    for it in items:
        s, e = _build_item(nfa, it)
        nfa.eps[cur].append(s)
        cur = e
    return start, cur


def _build_item(nfa, it):
    kind = it[0]
    if kind == "lit":
        s = nfa.new_state()
        e = nfa.new_state()
        nfa.trans[s] = ("lit", it[1], e)
        return s, e
    if kind == "any":
        s = nfa.new_state()
        e = nfa.new_state()
        nfa.trans[s] = ("any", None, e)
        return s, e
    if kind == "class":
        s = nfa.new_state()
        e = nfa.new_state()
        nfa.trans[s] = ("class", (it[1], it[2]), e)
        return s, e
    if kind == "star":
        s = nfa.new_state()
        m = nfa.new_state()
        e = nfa.new_state()
        nfa.eps[s].append(e)
        nfa.eps[s].append(m)
        nfa.trans[m] = ("any", None, m)
        nfa.eps[m].append(e)
        return s, e
    if kind == "group":
        s = nfa.new_state()
        e = nfa.new_state()
        for alt in it[1]:
            a_s, a_e = _build(nfa, alt)
            nfa.eps[s].append(a_s)
            nfa.eps[a_e].append(e)
        return s, e
    raise ValueError("内部解析错误")


class _Parser:
    def __init__(self, pattern):
        self.p = pattern
        self.n = len(pattern)
        self.i = 0

    def parse(self):
        items = self.parse_seq(False)
        if self.i < self.n:
            raise ValueError("模式解析异常")
        return items

    def parse_seq(self, in_brace):
        items = []
        while self.i < self.n:
            c = self.p[self.i]
            if c == "\\":
                if self.i + 1 >= self.n:
                    raise ValueError("末尾孤立反斜杠")
                items.append(("lit", self.p[self.i + 1]))
                self.i += 2
                continue
            if c == "*":
                self.i += 1
                if not (items and items[-1][0] == "star"):
                    items.append(("star",))
                continue
            if c == "?":
                self.i += 1
                items.append(("any",))
                continue
            if c == "[":
                items.append(self.parse_class())
                continue
            if c == "{":
                self.i += 1
                items.append(("group", self.parse_alts()))
                continue
            if c == "}":
                if in_brace:
                    return items
                raise ValueError("括号外多余的 }")
            if c == ",":
                if in_brace:
                    return items
                items.append(("lit", ","))
                self.i += 1
                continue
            items.append(("lit", c))
            self.i += 1
        return items

    def parse_alts(self):
        alts = []
        while True:
            seq = self.parse_seq(True)
            alts.append(seq)
            if self.i < self.n and self.p[self.i] == ",":
                self.i += 1
                continue
            if self.i < self.n and self.p[self.i] == "}":
                self.i += 1
                break
            raise ValueError("未闭合的 {")
        if len(alts) == 1 and not alts[0]:
            raise ValueError("空花括号 {}")
        return alts

    def parse_class(self):
        self.i += 1
        negate = False
        if self.i < self.n and self.p[self.i] == "!":
            negate = True
            self.i += 1
        items = []
        first = True
        while True:
            if self.i >= self.n:
                raise ValueError("未闭合的 [")
            c = self.p[self.i]
            if c == "]":
                if first:
                    raise ValueError("字符类不允许未转义的 ] 作为首字符")
                self.i += 1
                break
            first = False
            if c == "\\":
                if self.i + 1 >= self.n:
                    raise ValueError("未闭合的 [")
                lo = self.p[self.i + 1]
                self.i += 2
            else:
                lo = c
                self.i += 1

            if self.i + 1 < self.n and self.p[self.i] == "-" and self.p[self.i + 1] != "]":
                self.i += 1
                c2 = self.p[self.i]
                if c2 == "\\":
                    if self.i + 1 >= self.n:
                        raise ValueError("未闭合的 [")
                    hi = self.p[self.i + 1]
                    self.i += 2
                else:
                    hi = c2
                    self.i += 1
                if ord(lo) > ord(hi):
                    raise ValueError("反向范围")
                items.append((ord(lo), ord(hi)))
            else:
                items.append((ord(lo), ord(lo)))

        if not items:
            raise ValueError("空字符类")
        return ("class", negate, items)


def safe_glob_match(pattern: str, text: str) -> bool:
    parser = _Parser(pattern)
    items = parser.parse()

    nfa = _NFA()
    start, end = _build(nfa, items)

    cache = {}

    def closure(s):
        m = cache.get(s)
        if m is not None:
            return m
        seen = {s}
        st = [s]
        while st:
            u = st.pop()
            for v in nfa.eps[u]:
                if v not in seen:
                    seen.add(v)
                    st.append(v)
        m = 0
        for u in seen:
            m |= 1 << u
        cache[s] = m
        return m

    cur = closure(start)

    for ch in text:
        nxt = 0
        m = cur
        while m:
            low = m & -m
            s = low.bit_length() - 1
            m ^= low
            tr = nfa.trans[s]
            if tr is None:
                continue
            kind, data, target = tr
            if kind == "lit":
                if ch == data:
                    nxt |= closure(target)
            elif kind == "any":
                nxt |= closure(target)
            else:
                negate, ranges = data
                o = ord(ch)
                hit = False
                for lo, hi in ranges:
                    if lo <= o <= hi:
                        hit = True
                        break
                if hit != negate:
                    nxt |= closure(target)
        if nxt == 0:
            return False
        cur = nxt

    return bool((cur >> end) & 1)

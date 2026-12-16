def safe_glob_match(pattern: str, text: str) -> bool:
    n = len(pattern)
    # Build Thompson NFA: states[s] = list of (cond, next_state)
    # cond is None (epsilon), ("ANY",), ("STAR",), ("CHAR", ch), ("CLASS", neg, ranges)
    eps: list[list[int]] = []
    trans: list[list[tuple[tuple, int]]] = []

    def new_state() -> int:
        sid = len(eps)
        eps.append([])
        trans.append([])
        return sid

    def parse_seq(i: int, in_brace: bool) -> tuple[int, int, int]:
        start = new_state()
        cur = start
        while i < n:
            ch = pattern[i]
            if in_brace and ch in (",", "}"):
                break
            if ch == "}" and not in_brace:
                raise ValueError("Unmatched '}'")
            if ch == "\\":
                if i + 1 >= n:
                    raise ValueError("Trailing backslash")
                nxt = new_state()
                trans[cur].append((("CHAR", pattern[i + 1]), nxt))
                cur = nxt
                i += 2
            elif ch == "*":
                trans[cur].append((("ANY",), cur))
                i += 1
            elif ch == "?":
                nxt = new_state()
                trans[cur].append((("ANY",), nxt))
                cur = nxt
                i += 1
            elif ch == "[":
                i += 1
                neg = False
                if i < n and pattern[i] == "!":
                    neg = True
                    i += 1
                if i >= n or pattern[i] == "]":
                    raise ValueError("Empty or unclosed character class")
                items: list[tuple[int, int]] = []
                while i < n and pattern[i] != "]":
                    if pattern[i] == "\\":
                        if i + 1 >= n:
                            raise ValueError("Trailing backslash in class")
                        c1 = pattern[i + 1]
                        i += 2
                    else:
                        c1 = pattern[i]
                        i += 1
                    if i + 1 < n and pattern[i] == "-" and pattern[i + 1] != "]":
                        i += 1
                        if pattern[i] == "\\":
                            if i + 1 >= n:
                                raise ValueError("Trailing backslash in range")
                            c2 = pattern[i + 1]
                            i += 2
                        else:
                            c2 = pattern[i]
                            i += 1
                        if ord(c1) > ord(c2):
                            raise ValueError("Reversed range in class")
                        items.append((ord(c1), ord(c2)))
                    else:
                        items.append((ord(c1), ord(c1)))
                if i >= n or pattern[i] != "]":
                    raise ValueError("Unclosed character class")
                i += 1
                nxt = new_state()
                trans[cur].append((("CLASS", neg, tuple(items)), nxt))
                cur = nxt
            elif ch == "{":
                i += 1
                if i < n and pattern[i] == "}":
                    raise ValueError("Empty brace group")
                end_merge = new_state()
                while True:
                    b_start, b_end, i = parse_seq(i, True)
                    eps[cur].append(b_start)
                    eps[b_end].append(end_merge)
                    if i >= n:
                        raise ValueError("Unclosed '{'")
                    if pattern[i] == ",":
                        i += 1
                    elif pattern[i] == "}":
                        i += 1
                        break
                cur = end_merge
            else:
                nxt = new_state()
                trans[cur].append((("CHAR", ch), nxt))
                cur = nxt
                i += 1
        return start, cur, i

    start_s, accept_s, end_i = parse_seq(0, False)
    if end_i != n:
        raise ValueError("Unexpected trailing characters")

    def closure(states: set[int]) -> set[int]:
        stack = list(states)
        res = set(states)
        while stack:
            u = stack.pop()
            for v in eps[u]:
                if v not in res:
                    res.add(v)
                    stack.append(v)
        return res

    cur_states = closure({start_s})
    for ch in text:
        code = ord(ch)
        nxt_states: set[int] = set()
        for u in cur_states:
            for cond, v in trans[u]:
                kind = cond[0]
                if kind == "ANY":
                    nxt_states.add(v)
                elif kind == "CHAR":
                    if ch == cond[1]:
                        nxt_states.add(v)
                else:
                    neg, ranges = cond[1], cond[2]
                    hit = any(lo <= code <= hi for lo, hi in ranges)
                    if hit != neg:
                        nxt_states.add(v)
        if not nxt_states:
            return False
        cur_states = closure(nxt_states)

    return accept_s in cur_states

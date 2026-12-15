from collections import deque


def max_token_harvest(text: str, patterns: list[tuple[str, int, int]]) -> int:
    n = len(text)
    if n == 0:
        return 0
    merged: dict[str, list] = {}
    for pat, score, flag in patterns:
        g = merged.get(pat)
        if g is None:
            merged[pat] = [score, flag]
        else:
            g[0] += score
            g[1] ^= flag

    children: list[list[int]] = [[-1] * 26]
    depth = [0]
    own: list[tuple | None] = [None]
    for pat, (score, flag) in merged.items():
        v = 0
        for ch in pat:
            c = ord(ch) - 97
            u = children[v][c]
            if u == -1:
                u = len(children)
                children[v][c] = u
                children.append([-1] * 26)
                depth.append(depth[v] + 1)
                own.append(None)
            v = u
        own[v] = (score, flag, depth[v])

    nodes = len(children)
    fail = [0] * nodes
    best0: list[tuple | None] = [None] * nodes
    best1: list[tuple | None] = [None] * nodes
    q = deque()
    for c in range(26):
        u = children[0][c]
        if u != -1:
            fail[u] = 0
            q.append(u)
        else:
            children[0][c] = 0
    while q:
        v = q.popleft()
        f = fail[v]
        o = own[v]
        if o is None:
            best0[v] = best0[f]
            best1[v] = best1[f]
        elif o[1] == 0:
            best0[v] = (o[2], o[0])
            best1[v] = best1[f]
        else:
            best0[v] = best0[f]
            best1[v] = (o[2], o[0])
        for c in range(26):
            u = children[v][c]
            if u != -1:
                fail[u] = children[f][c]
                q.append(u)
            else:
                children[v][c] = children[f][c]

    NEG = -(10 ** 30)
    # M[j+1] = best score of a last fragment ending at position <= j
    m0 = [NEG] * (n + 1)
    m1 = [NEG] * (n + 1)
    ms = [NEG] * (n + 1)
    ans = 0
    state = 0
    last = n - 1
    for r, ch in enumerate(text):
        state = children[state][ord(ch) - 97]
        tax_here = 5 if r == last else 0
        cur0 = NEG
        cur1 = NEG
        share0 = NEG
        share1 = NEG
        for flag in (0, 1):
            cand = best0[state] if flag == 0 else best1[state]
            if cand is None:
                continue
            L, score = cand
            l = r - L + 1
            if l < 0:
                continue
            tax = 5 if (l == 0 or r == last) else 0
            value = score - tax
            v0 = m0[l]
            v1 = m1[l]
            if L >= 2:
                s = ms[l + 1]
                if s > v1:
                    v1 = s
            same = -abs(score)
            diff = 2 * score
            if flag == 0:
                c0 = v0 + same - tax
                c1 = v1 + diff - tax
            else:
                c0 = v0 + diff - tax
                c1 = v1 + same - tax
            if c0 > value:
                value = c0
            if c1 > value:
                value = c1
            if flag == 0:
                cur0 = value
                if L >= 2:
                    share0 = value
            else:
                cur1 = value
                if L >= 2:
                    share1 = value
            if value > ans:
                ans = value
        a = m0[r]
        if cur0 > a:
            a = cur0
        m0[r + 1] = a
        a = m1[r]
        if cur1 > a:
            a = cur1
        m1[r + 1] = a
        a = ms[r]
        if share1 > a:
            a = share1
        ms[r + 1] = a
    return ans

from collections import deque


def max_token_harvest(text: str, patterns: list[tuple[str, int, int]]) -> int:
    merged: dict[str, list[int]] = {}
    for pat, score, flag in patterns:
        old = merged.get(pat)
        if old is None:
            merged[pat] = [score, flag & 1]
        else:
            old[0] += score
            old[1] ^= flag & 1

    # ---------- trie ----------
    nxt = [[0] * 26]
    fail = [0]
    own0: list = [None]  # (length, score) of the longest-camp-0 pattern ending exactly here
    own1: list = [None]
    for pat, (score, flag) in merged.items():
        cur = 0
        for ch in pat:
            c = ord(ch) - 97
            v = nxt[cur][c]
            if v == 0:
                v = len(nxt)
                nxt.append([0] * 26)
                fail.append(0)
                own0.append(None)
                own1.append(None)
                nxt[cur][c] = v
            cur = v
        if flag == 0:
            own0[cur] = (len(pat), score)
        else:
            own1[cur] = (len(pat), score)

    size = len(nxt)
    best0: list = [None] * size
    best1: list = [None] * size
    root = nxt[0]
    q = deque()
    for c in range(26):
        v = root[c]
        if v:
            q.append(v)
    while q:
        u = q.popleft()
        fu = fail[u]
        o = own0[u]
        best0[u] = o if o is not None else best0[fu]
        o = own1[u]
        best1[u] = o if o is not None else best1[fu]
        row = nxt[u]
        frow = nxt[fu]
        for c in range(26):
            v = row[c]
            if v:
                fail[v] = frow[c]
                q.append(v)
            else:
                row[c] = frow[c]

    # ---------- scan ----------
    n = len(text)
    if n == 0:
        return 0
    cand0: list = [None] * n
    cand1: list = [None] * n
    state = 0
    for r, ch in enumerate(text):
        state = nxt[state][ord(ch) - 97]
        cand0[r] = best0[state]
        cand1[r] = best1[state]

    # ---------- DP ----------
    NEG = float("-inf")
    dp0 = [NEG] * n
    dp1 = [NEG] * n
    pm0 = [NEG] * n    # prefix max of dp0
    pm1s = [NEG] * n   # prefix max of dp1 where previous camp-1 hit has length < 2
    pm1l = [NEG] * n   # prefix max of dp1 where previous camp-1 hit has length >= 2
    m0 = m1s = m1l = NEG
    last = n - 1
    for r in range(n):
        c0 = cand0[r]
        c1 = cand1[r]
        if c0 is not None:
            ln, sc = c0
            b = r - ln
            v = sc
            if b >= 0:
                x = pm0[b]
                if x != NEG:
                    y = x - (sc if sc >= 0 else -sc)
                    if y > v:
                        v = y
                x = pm1s[b]
                y = pm1l[b + 1] if ln >= 2 else pm1l[b]
                if y > x:
                    x = y
                if x != NEG:
                    y = x + 2 * sc
                    if y > v:
                        v = y
            elif ln >= 2:
                x = pm1l[0]
                if x != NEG:
                    y = x + 2 * sc
                    if y > v:
                        v = y
            if r - ln + 1 == 0 or r == last:
                v -= 5
            dp0[r] = v
        if c1 is not None:
            ln, sc = c1
            b = r - ln
            v = sc
            if b >= 0:
                x = pm1s[b]
                y = pm1l[b + 1] if ln >= 2 else pm1l[b]
                if y > x:
                    x = y
                if x != NEG:
                    y = x - (sc if sc >= 0 else -sc)
                    if y > v:
                        v = y
                x = pm0[b]
                if x != NEG:
                    y = x + 2 * sc
                    if y > v:
                        v = y
            elif ln >= 2:
                x = pm1l[0]
                if x != NEG:
                    y = x - (sc if sc >= 0 else -sc)
                    if y > v:
                        v = y
            if r - ln + 1 == 0 or r == last:
                v -= 5
            dp1[r] = v
        x = dp0[r]
        if x > m0:
            m0 = x
        pm0[r] = m0
        x = dp1[r]
        if x != NEG:
            if c1[0] < 2:
                if x > m1s:
                    m1s = x
            elif x > m1l:
                m1l = x
        pm1s[r] = m1s
        pm1l[r] = m1l

    best = 0
    for x in dp0:
        if x > best:
            best = x
    for x in dp1:
        if x > best:
            best = x
    return best

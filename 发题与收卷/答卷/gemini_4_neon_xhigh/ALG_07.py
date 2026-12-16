from collections import deque


def max_token_harvest(text: str, patterns: list[tuple[str, int, int]]) -> int:
    n = len(text)
    if n == 0 or not patterns:
        return 0

    merged: dict[str, list[int]] = {}
    for pat, sc, fl in patterns:
        rec = merged.get(pat)
        if rec is None:
            merged[pat] = [sc, fl]
        else:
            rec[0] += sc
            rec[1] ^= fl

    # Build Aho-Corasick
    nxt: list[dict[str, int]] = [{}]
    fail: list[int] = [0]
    best0: list[tuple[int, int] | None] = [None]
    best1: list[tuple[int, int] | None] = [None]

    for pat, (sc, fl) in merged.items():
        u = 0
        for ch in pat:
            v = nxt[u].get(ch)
            if v is None:
                v = len(nxt)
                nxt[u][ch] = v
                nxt.append({})
                fail.append(0)
                best0.append(None)
                best1.append(None)
            u = v
        cand = (len(pat), sc)
        if fl == 0:
            if best0[u] is None or cand[0] > best0[u][0]:
                best0[u] = cand
        else:
            if best1[u] is None or cand[0] > best1[u][0]:
                best1[u] = cand

    q = deque()
    for ch, v in nxt[0].items():
        q.append(v)
    while q:
        u = q.popleft()
        f = fail[u]
        if best0[u] is None and best0[f] is not None:
            best0[u] = best0[f]
        if best1[u] is None and best1[f] is not None:
            best1[u] = best1[f]
        for ch, v in nxt[u].items():
            p = f
            while p and ch not in nxt[p]:
                p = fail[p]
            fail[v] = nxt[p].get(ch, 0)
            q.append(v)

    NEG_INF = -10**30
    pref0 = [NEG_INF] * n
    pref1_any = [NEG_INF] * n
    pref1_ge2 = [NEG_INF] * n
    ans = 0

    u = 0
    for r, ch in enumerate(text):
        while u and ch not in nxt[u]:
            u = fail[u]
        u = nxt[u].get(ch, 0)

        cur0 = NEG_INF
        cur1_any = NEG_INF
        cur1_ge2 = NEG_INF

        b0 = best0[u]
        if b0 is not None:
            L, sc = b0
            l = r - L + 1
            tax = 5 if (l == 0 or r == n - 1) else 0
            val = sc - tax
            if l > 0:
                if pref0[l - 1] > NEG_INF:
                    cand = pref0[l - 1] - abs(sc) - tax
                    if cand > val:
                        val = cand
                if pref1_any[l - 1] > NEG_INF:
                    cand = pref1_any[l - 1] + 2 * sc - tax
                    if cand > val:
                        val = cand
            if L >= 2 and pref1_ge2[l] > NEG_INF:
                cand = pref1_ge2[l] + 2 * sc - tax
                if cand > val:
                    val = cand
            cur0 = val
            if val > ans:
                ans = val

        b1 = best1[u]
        if b1 is not None:
            L, sc = b1
            l = r - L + 1
            tax = 5 if (l == 0 or r == n - 1) else 0
            val = sc - tax
            if l > 0:
                if pref0[l - 1] > NEG_INF:
                    cand = pref0[l - 1] + 2 * sc - tax
                    if cand > val:
                        val = cand
                if pref1_any[l - 1] > NEG_INF:
                    cand = pref1_any[l - 1] - abs(sc) - tax
                    if cand > val:
                        val = cand
            if L >= 2 and pref1_ge2[l] > NEG_INF:
                cand = pref1_ge2[l] - abs(sc) - tax
                if cand > val:
                    val = cand
            cur1_any = val
            if L >= 2:
                cur1_ge2 = val
            if val > ans:
                ans = val

        if r > 0:
            pref0[r] = cur0 if cur0 > pref0[r - 1] else pref0[r - 1]
            pref1_any[r] = cur1_any if cur1_any > pref1_any[r - 1] else pref1_any[r - 1]
            pref1_ge2[r] = cur1_ge2 if cur1_ge2 > pref1_ge2[r - 1] else pref1_ge2[r - 1]
        else:
            pref0[0] = cur0
            pref1_any[0] = cur1_any
            pref1_ge2[0] = cur1_ge2

    return ans

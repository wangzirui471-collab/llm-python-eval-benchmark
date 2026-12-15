from collections import deque


def max_token_harvest(text: str, patterns: list[tuple[str, int, int]]) -> int:
    n = len(text)
    if n == 0 or not patterns:
        return 0

    # ---------- 合并重复模式：score 累加，flag 异或 ----------
    merged = {}
    for pat, score, flag in patterns:
        cur = merged.get(pat)
        if cur is None:
            merged[pat] = [score, flag]
        else:
            cur[0] += score
            cur[1] ^= flag

    # ---------- Aho-Corasick ----------
    trie = [{}]
    out0 = [None]
    out1 = [None]
    for pat, (score, flag) in merged.items():
        node = 0
        for ch in pat:
            nxt = trie[node].get(ch)
            if nxt is None:
                nxt = len(trie)
                trie.append({})
                out0.append(None)
                out1.append(None)
                trie[node][ch] = nxt
            node = nxt
        if flag == 0:
            out0[node] = (len(pat), score)
        else:
            out1[node] = (len(pat), score)

    size = len(trie)
    fail = [0] * size
    best0 = [None] * size
    best1 = [None] * size
    dq = deque()
    for ch, nxt in trie[0].items():
        fail[nxt] = 0
        dq.append(nxt)
    while dq:
        node = dq.popleft()
        f = fail[node]
        best0[node] = out0[node] if out0[node] is not None else best0[f]
        best1[node] = out1[node] if out1[node] is not None else best1[f]
        for ch, nxt in trie[node].items():
            fail[nxt] = trie[f].get(ch, 0)
            dq.append(nxt)

    # ---------- 线性前缀最值 DP ----------
    NEG = float("-inf")
    PM0 = [NEG] * n    # 以 0 号阵营结尾的前缀最大值
    PM1 = [NEG] * n    # 以 1 号阵营结尾的前缀最大值
    PM1L = [NEG] * n   # 以 1 号阵营且长度 >= 2 结尾的前缀最大值

    ans = 0
    node = 0
    for r in range(n):
        ch = text[r]
        while node and ch not in trie[node]:
            node = fail[node]
        node = trie[node].get(ch, 0)

        f0 = NEG
        f1 = NEG
        f1l = NEG

        for c, cand in ((0, best0[node]), (1, best1[node])):
            if cand is None:
                continue
            L, score = cand
            l = r - L + 1
            if l < 0:
                continue
            t_strict = r - L
            t_relax = l

            best = score  # 作为序列第 1 项

            same_pm = PM0 if c == 0 else PM1
            diff_pm = PM1 if c == 0 else PM0

            # 同阵营连击：-abs(score)
            prev = same_pm[t_strict] if t_strict >= 0 else NEG
            if c == 1 and L >= 2 and PM1L[t_relax] > prev:
                prev = PM1L[t_relax]
            if prev > NEG:
                v = -abs(score) + prev
                if v > best:
                    best = v

            # 异阵营交替：score * 2
            prev = diff_pm[t_strict] if t_strict >= 0 else NEG
            if c == 0 and L >= 2 and PM1L[t_relax] > prev:
                prev = PM1L[t_relax]
            if prev > NEG:
                v = score * 2 + prev
                if v > best:
                    best = v

            if l == 0 or r == n - 1:
                best -= 5

            if best > ans:
                ans = best

            if c == 0:
                f0 = best
            else:
                f1 = best
                if L >= 2:
                    f1l = best

        p0 = PM0[r - 1] if r > 0 else NEG
        PM0[r] = f0 if f0 > p0 else p0
        p1 = PM1[r - 1] if r > 0 else NEG
        PM1[r] = f1 if f1 > p1 else p1
        p1l = PM1L[r - 1] if r > 0 else NEG
        PM1L[r] = f1l if f1l > p1l else p1l

    return ans

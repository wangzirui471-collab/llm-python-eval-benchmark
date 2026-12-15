def schedule_cooling_jobs(jobs: list[tuple[int, int, int, int]]) -> int:
    valid = []
    for s, e, w, t in jobs:
        if s < e:
            valid.append((s, e, w, t))
    if not valid:
        return 0
    valid.sort(key=lambda x: x[0])
    n = len(valid)

    rel = [0] * n
    starts = [0] * n
    for i, (s, e, w, t) in enumerate(valid):
        starts[i] = s
        if t % 2 == 0:
            rel[i] = 2 * e - s
        else:
            r1 = s + 1
            r2 = e - 1
            rel[i] = r1 if r1 > r2 else r2

    coords = sorted(set(rel) | set(starts))
    pos = {v: i + 1 for i, v in enumerate(coords)}
    m = len(coords)
    NEG = float("-inf")
    tree_odd = [NEG] * (m + 1)   # max dp[i][0] (i at odd position) indexed by release time
    tree_even = [NEG] * (m + 1)  # max dp[i][1] (i at even position)

    def update(tree, i, val):
        while i <= m:
            if tree[i] < val:
                tree[i] = val
            i += i & -i

    def query(tree, i):
        res = NEG
        while i > 0:
            if tree[i] > res:
                res = tree[i]
            i -= i & -i
        return res

    best = 0
    for i in range(n):
        s, e, w, t = valid[i]
        q = pos[starts[i]]
        prev_even = query(tree_even, q)  # predecessor at even position
        prev_odd = query(tree_odd, q)    # predecessor at odd position
        dp_odd = w + (prev_even if prev_even > 0 else 0)
        dp_even = (w // 2 if w >= 0 else -w) + prev_odd  # -inf when no predecessor
        if dp_odd > best:
            best = dp_odd
        if dp_even > best:
            best = dp_even
        p = pos[rel[i]]
        update(tree_odd, p, dp_odd)
        if prev_odd != NEG:
            update(tree_even, p, dp_even)
    return best

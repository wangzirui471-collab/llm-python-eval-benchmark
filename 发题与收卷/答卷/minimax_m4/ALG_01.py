def schedule_cooling_jobs(jobs: list[tuple[int, int, int, int]]) -> int:
    items = [j for j in jobs if j[0] < j[1]]
    n = len(items)
    if n == 0:
        return 0
    items.sort(key=lambda x: x[0])

    # 每个任务的“释放时间”：下一个任务允许的最小起始时刻
    rel = [0] * n
    for i, (s, e, w, t) in enumerate(items):
        if t % 2 == 0:
            rel[i] = e + (e - s)
        else:
            r1 = s + 1
            r2 = e - 1
            rel[i] = r1 if r1 > r2 else r2

    coords = sorted(set(rel) | set(x[0] for x in items))
    pos = {v: i + 1 for i, v in enumerate(coords)}
    m = len(coords)

    NEG = float("-inf")
    bit_odd = [NEG] * (m + 1)   # 以奇数位结尾的最优值，按释放时间索引
    bit_even = [NEG] * (m + 1)  # 以偶数位结尾的最优值

    def upd(tree, i, val):
        while i <= m:
            if tree[i] < val:
                tree[i] = val
            i += i & -i

    def qry(tree, i):
        res = NEG
        while i > 0:
            if tree[i] > res:
                res = tree[i]
            i -= i & -i
        return res

    best = 0
    for i, (s, e, w, t) in enumerate(items):
        q = pos[s]
        prev_even = qry(bit_even, q)
        prev_odd = qry(bit_odd, q)

        # 奇数位：可以直接作为第 1 个，也可以接在某个偶数位任务之后
        d_odd = w + (prev_even if prev_even > 0 else 0)
        if d_odd > best:
            best = d_odd

        p = pos[rel[i]]
        upd(bit_odd, p, d_odd)

        # 偶数位：必须紧跟在某个奇数位任务之后
        if prev_odd != NEG:
            gain = w // 2 if w >= 0 else -w
            d_even = gain + prev_odd
            if d_even > best:
                best = d_even
            upd(bit_even, p, d_even)

    return best

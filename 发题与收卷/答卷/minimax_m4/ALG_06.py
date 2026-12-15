from bisect import bisect_left, bisect_right


def solve_window_dominance(
    points: list[tuple[int, int, int]],
    queries: list[tuple[int, int, int]],
) -> list[int]:
    agg = {}
    for x, y, val in points:
        key = (x, y)
        cur = agg.get(key)
        if cur is None:
            agg[key] = [1, val]
        else:
            cur[0] += 1
            cur[1] ^= val

    surv = [(x, y, xr) for (x, y), (cnt, xr) in agg.items() if cnt & 1]

    ans = [0] * len(queries)
    if not surv:
        return ans

    ys = sorted({s[1] for s in surv})
    m = len(ys)
    ypos = {v: i + 1 for i, v in enumerate(ys)}

    by_parity = {0: [], 1: []}
    for x, y, eff in surv:
        by_parity[(x + y) & 1].append((x, y, eff))

    q0 = [i for i, q in enumerate(queries) if q[2] == 0]
    q1 = [i for i, q in enumerate(queries) if q[2] == 1]

    def sweep(group, qidx, mode):
        res = {}
        bit = [0] * (m + 1)

        def add(i, v):
            while i <= m:
                bit[i] += v
                i += i & -i

        def pre(i):
            s = 0
            while i > 0:
                s += bit[i]
                i -= i & -i
            return s

        arr = sorted(group)
        if mode == 0:
            order = sorted(qidx, key=lambda i: queries[i][0])
            p = 0
            for i in order:
                qx, qy, _ = queries[i]
                while p < len(arr) and arr[p][0] <= qx:
                    add(ypos[arr[p][1]], arr[p][2])
                    p += 1
                res[i] = pre(bisect_right(ys, qy))
        else:
            order = sorted(qidx, key=lambda i: -queries[i][0])
            p = len(arr) - 1
            for i in order:
                qx, qy, _ = queries[i]
                while p >= 0 and arr[p][0] >= qx:
                    add(ypos[arr[p][1]], arr[p][2])
                    p -= 1
                res[i] = pre(bisect_left(ys, qy))
        return res

    s0_m0 = sweep(by_parity[0], q0, 0)
    s1_m0 = sweep(by_parity[1], q0, 0)
    s0_m1 = sweep(by_parity[0], q1, 1)
    s1_m1 = sweep(by_parity[1], q1, 1)

    for i in q0:
        qp = (queries[i][0] + queries[i][1]) & 1
        if qp == 0:
            ans[i] = s0_m0[i] - s1_m0[i]
        else:
            ans[i] = s1_m0[i] - s0_m0[i]

    for i in q1:
        qp = (queries[i][0] + queries[i][1]) & 1
        if qp == 0:
            ans[i] = s0_m1[i] - s1_m1[i]
        else:
            ans[i] = s1_m1[i] - s0_m1[i]

    return ans

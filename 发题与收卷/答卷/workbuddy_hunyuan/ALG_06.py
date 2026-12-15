from bisect import bisect_left, bisect_right


def solve_window_dominance(
    points: list[tuple[int, int, int]],
    queries: list[tuple[int, int, int]],
) -> list[int]:
    groups: dict[tuple[int, int], list] = {}
    for x, y, val in points:
        key = (x, y)
        g = groups.get(key)
        if g is None:
            groups[key] = [1, val]
        else:
            g[0] += 1
            g[1] ^= val
    surv = []
    for (x, y), (cnt, eff) in groups.items():
        if cnt & 1:
            surv.append((x, y, eff, (x + y) & 1))
    surv.sort(key=lambda p: p[1])
    ys = [p[1] for p in surv]
    n = len(ys)
    Q = len(queries)
    ans = [0] * Q

    bit0 = [0] * (n + 1)
    bit1 = [0] * (n + 1)

    def add(i: int, delta: int, par: int) -> None:
        bit = bit0 if par == 0 else bit1
        while i <= n:
            bit[i] += delta
            i += i & -i

    def pref(i: int, par: int) -> int:
        bit = bit0 if par == 0 else bit1
        s = 0
        while i > 0:
            s += bit[i]
            i -= i & -i
        return s

    def run(mode: int) -> None:
        if mode == 0:
            order = sorted(range(len(surv)), key=lambda i: surv[i][0])
            qorder = sorted(
                (i for i in range(Q) if queries[i][2] == 0),
                key=lambda i: queries[i][0],
            )
            reverse = False
        else:
            order = sorted(range(len(surv)), key=lambda i: surv[i][0], reverse=True)
            qorder = sorted(
                (i for i in range(Q) if queries[i][2] == 1),
                key=lambda i: queries[i][0],
                reverse=True,
            )
            reverse = True
        p = 0
        cnt = len(order)
        for qi in qorder:
            qx, qy, _ = queries[qi]
            while p < cnt:
                x, y, eff, par = surv[order[p]]
                if (x > qx) if not reverse else (x < qx):
                    break
                add(bisect_left(ys, y) + 1, eff, par)
                p += 1
            hi = bisect_right(ys, qy) if mode == 0 else bisect_left(ys, qy)
            qp = (qx + qy) & 1
            s_same = pref(hi, qp)
            s_total = s_same + pref(hi, 1 - qp)
            ans[qi] = 2 * s_same - s_total
        # clear the BIT for the second pass
        bit0[:] = [0] * (n + 1)
        bit1[:] = [0] * (n + 1)

    run(0)
    run(1)
    return ans

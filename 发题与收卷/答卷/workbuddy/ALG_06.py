from bisect import bisect_right


def solve_window_dominance(
    points: list[tuple[int, int, int]],
    queries: list[tuple[int, int, int]],
) -> list[int]:
    groups: dict[tuple[int, int], list[int]] = {}
    for x, y, v in points:
        g = groups.get((x, y))
        if g is None:
            groups[(x, y)] = [1, v]
        else:
            g[0] += 1
            g[1] ^= v
    px: list[int] = []
    py: list[int] = []
    pv: list[int] = []
    for (x, y), (cnt, xr) in groups.items():
        if cnt & 1:
            px.append(x)
            py.append(y)
            pv.append(xr if (x + y) % 2 == 0 else -xr)
    nq = len(queries)
    res = [0] * nq
    if not px:
        return res

    npts = len(px)
    order = sorted(range(npts), key=lambda i: px[i])
    px = [px[i] for i in order]
    py = [py[i] for i in order]
    pv = [pv[i] for i in order]

    ys = sorted(set(py))
    m = len(ys)
    yr = {v: i + 1 for i, v in enumerate(ys)}
    tree = [0] * (m + 1)

    # prefix sums over y (for mode 1: everything with y < qy)
    yorder = sorted(range(npts), key=lambda i: py[i])
    all_y = [py[i] for i in yorder]
    pref = [0] * (npts + 1)
    acc = 0
    for t, i in enumerate(yorder):
        acc += pv[i]
        pref[t + 1] = acc

    qorder = []
    for qi, (qx, qy, mode) in enumerate(queries):
        if mode == 0:
            qorder.append((qx, qy, qi))
        else:
            qorder.append((qx - 1, qy - 1, qi))
    qorder.sort()

    S = [0] * nq
    j = 0
    for X, Y, qi in qorder:
        while j < npts and px[j] <= X:
            i = yr[py[j]]
            v = pv[j]
            while i <= m:
                tree[i] += v
                i += i & -i
            j += 1
        i = bisect_right(ys, Y)
        s = 0
        while i > 0:
            s += tree[i]
            i -= i & -i
        S[qi] = s

    for qi, (qx, qy, mode) in enumerate(queries):
        if mode == 0:
            eo = S[qi]
        else:
            eo = pref[bisect_right(all_y, qy - 1)] - S[qi]
        res[qi] = eo if (qx + qy) % 2 == 0 else -eo
    return res

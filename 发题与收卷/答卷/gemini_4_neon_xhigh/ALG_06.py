from bisect import bisect_left


def solve_window_dominance(
    points: list[tuple[int, int, int]],
    queries: list[tuple[int, int, int]],
) -> list[int]:
    grouped: dict[tuple[int, int], list[int]] = {}
    for x, y, val in points:
        key = (x, y)
        rec = grouped.get(key)
        if rec is None:
            grouped[key] = [1, val]
        else:
            rec[0] += 1
            rec[1] ^= val

    surviving: list[tuple[int, int, int]] = []
    ys_set: set[int] = set()
    for (x, y), (cnt, xval) in grouped.items():
        if cnt & 1:
            signed_val = xval if ((x + y) & 1) == 0 else -xval
            surviving.append((x, y, signed_val))
            ys_set.add(y)

    if not queries:
        return []
    if not surviving:
        return [0] * len(queries)

    ys = sorted(ys_set)
    m = len(ys)

    def bit_add(bit: list[int], idx: int, delta: int) -> None:
        while idx <= m:
            bit[idx] += delta
            idx += idx & -idx

    def bit_sum(bit: list[int], idx: int) -> int:
        s = 0
        while idx > 0:
            s += bit[idx]
            idx -= idx & -idx
        return s

    ans = [0] * len(queries)
    q0: list[tuple[int, int, int]] = []
    q1: list[tuple[int, int, int]] = []
    for idx, (qx, qy, mode) in enumerate(queries):
        if mode == 0:
            q0.append((qx, qy, idx))
        else:
            q1.append((qx, qy, idx))

    # Mode 0: x <= qx, y <= qy
    if q0:
        surviving.sort(key=lambda p: p[0])
        q0.sort(key=lambda q: q[0])
        bit = [0] * (m + 1)
        p_idx = 0
        n_pts = len(surviving)
        for qx, qy, idx in q0:
            while p_idx < n_pts and surviving[p_idx][0] <= qx:
                _, y, sval = surviving[p_idx]
                bit_add(bit, bisect_left(ys, y) + 1, sval)
                p_idx += 1
            r = bisect_left(ys, qy + 1)
            total = bit_sum(bit, r)
            ans[idx] = total if ((qx + qy) & 1) == 0 else -total

    # Mode 1: x >= qx, y < qy
    if q1:
        surviving.sort(key=lambda p: p[0], reverse=True)
        q1.sort(key=lambda q: q[0], reverse=True)
        bit = [0] * (m + 1)
        p_idx = 0
        n_pts = len(surviving)
        for qx, qy, idx in q1:
            while p_idx < n_pts and surviving[p_idx][0] >= qx:
                _, y, sval = surviving[p_idx]
                bit_add(bit, bisect_left(ys, y) + 1, sval)
                p_idx += 1
            r = bisect_left(ys, qy)
            total = bit_sum(bit, r)
            ans[idx] = total if ((qx + qy) & 1) == 0 else -total

    return ans

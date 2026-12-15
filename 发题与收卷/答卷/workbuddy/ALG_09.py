def solve_switch_network(
    n: int,
    costs: list[tuple[int, int]],
    constraints: list[tuple],
    comp_penalty: int,
    require_odd_total: bool,
) -> tuple[int, list[int]] | None:
    parent = list(range(n))
    rel = [0] * n  # x[u] ^ x[parent[u]]
    size = [1] * n

    def find(x: int):
        r = 0
        y = x
        while parent[y] != y:
            r ^= rel[y]
            y = parent[y]
        root = y
        rx = r
        y = x
        acc = 0
        while parent[y] != y:
            ny = parent[y]
            old = rel[y]
            parent[y] = root
            rel[y] = rx ^ acc
            acc ^= old
            y = ny
        return root, rx

    for con in constraints:
        kind = con[0]
        if kind == "EQ":
            r = 0
        elif kind == "NEQ":
            r = 1
        elif kind == "PARITY_LOCK":
            r = (con[1] ^ con[2]) & 1
        else:
            continue
        u = con[1]
        v = con[2]
        ru, pu = find(u)
        rv, pv = find(v)
        if ru == rv:
            if (pu ^ pv) != r:
                return None
            continue
        if size[ru] < size[rv]:
            parent[ru] = rv
            rel[ru] = pu ^ r ^ pv
            size[rv] += size[ru]
        else:
            parent[rv] = ru
            rel[rv] = pv ^ r ^ pu
            size[ru] += size[rv]

    fixed: dict[int, int] = {}
    for con in constraints:
        if con[0] == "FIX":
            ru, pu = find(con[1])
            off = con[2] ^ pu
            if ru in fixed:
                if fixed[ru] != off:
                    return None
            else:
                fixed[ru] = off

    roots = [0] * n
    relr = [0] * n  # x[u] ^ x[root]
    for u in range(n):
        r, b = find(u)
        roots[u] = r
        relr[u] = b

    members: dict[int, list[int]] = {}
    for u in range(n):
        members.setdefault(roots[u], []).append(u)

    comp_info = []  # (min_node, options) where options = [(cost, parity, min_node_value)]
    for r, mem in members.items():
        mem.sort()
        c0 = 0
        c1 = 0
        ones0 = 0
        for u in mem:
            b = relr[u]
            cu = costs[u]
            c0 += cu[b]
            c1 += cu[b ^ 1]
            ones0 += b
        sz = len(mem)
        ones1 = sz - ones0
        if sz >= 2:
            if ones0 & 1:
                c0 += comp_penalty
            if ones1 & 1:
                c1 += comp_penalty
        mn = mem[0]
        if r in fixed:
            if fixed[r] == 0:
                opts = [(c0, ones0 & 1, relr[mn])]
            else:
                opts = [(c1, ones1 & 1, relr[mn] ^ 1)]
        else:
            o0 = (c0, ones0 & 1, relr[mn])
            o1 = (c1, ones1 & 1, relr[mn] ^ 1)
            opts = [o0, o1] if relr[mn] == 0 else [o1, o0]
        comp_info.append((mn, r, opts))
    comp_info.sort()

    m = len(comp_info)
    INF = None
    suf = [[INF, INF] for _ in range(m + 1)]
    suf[m][0] = 0
    for i in range(m - 1, -1, -1):
        opts = comp_info[i][2]
        nxt = suf[i + 1]
        cur = suf[i]
        for p in (0, 1):
            best = INF
            for c, par, _mv in opts:
                s = nxt[p ^ par]
                if s is not None:
                    cand = c + s
                    if best is None or cand < best:
                        best = cand
            cur[p] = best

    target = 1 if require_odd_total else 0
    if suf[0][target] is None:
        return None
    assignment = [0] * n
    p = target
    for i in range(m):
        opts = comp_info[i][2]
        want = suf[i][p]
        chosen = None
        for c, par, _mv in opts:
            s = suf[i + 1][p ^ par]
            if s is not None and c + s == want:
                chosen = (c, par, _mv)
                break
        c, par, mv = chosen
        r = comp_info[i][1]
        off = 0 if mv == relr[comp_info[i][0]] else 1
        for u in members[r]:
            assignment[u] = relr[u] ^ off
        p ^= par
    return suf[0][target], assignment

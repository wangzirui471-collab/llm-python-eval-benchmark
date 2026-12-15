def solve_switch_network(
    n: int,
    costs: list[tuple[int, int]],
    constraints: list[tuple],
    comp_penalty: int,
    require_odd_total: bool,
) -> tuple[int, list[int]] | None:
    if n == 0:
        return None if require_odd_total else (0, [])

    adj = [[] for _ in range(n)]
    fixes = []
    for c in constraints:
        kind = c[0]
        if kind == "EQ":
            u, v = c[1], c[2]
            adj[u].append((v, 0))
            adj[v].append((u, 0))
        elif kind == "NEQ":
            u, v = c[1], c[2]
            adj[u].append((v, 1))
            adj[v].append((u, 1))
        elif kind == "PARITY_LOCK":
            u, v = c[1], c[2]
            x = (u ^ v) & 1
            adj[u].append((v, x))
            adj[v].append((u, x))
        elif kind == "FIX":
            fixes.append((c[1], c[2]))

    comp_of = [-1] * n
    rel = [0] * n
    comps = []
    for root in range(n):
        if comp_of[root] != -1:
            continue
        cid = len(comps)
        comp_of[root] = cid
        rel[root] = 0
        st = [root]
        nodes = []
        while st:
            u = st.pop()
            nodes.append(u)
            for v, x in adj[u]:
                want = rel[u] ^ x
                if comp_of[v] == -1:
                    comp_of[v] = cid
                    rel[v] = want
                    st.append(v)
                elif rel[v] != want:
                    return None
        comps.append(nodes)

    K = len(comps)
    forced = [None] * K
    for u, val in fixes:
        c = comp_of[u]
        b = val ^ rel[u]
        if forced[c] is None:
            forced[c] = b
        elif forced[c] != b:
            return None

    opt = []
    for ci, nodes in enumerate(comps):
        size = len(nodes)
        c1 = 0
        for u in nodes:
            if rel[u] == 1:
                c1 += 1
        c0 = size - c1
        opts = []
        for b in (0, 1):
            if forced[ci] is not None and forced[ci] != b:
                continue
            cost = 0
            for u in nodes:
                cost += costs[u][b ^ rel[u]]
            cnt1 = c1 if b == 0 else c0
            if size >= 2 and (cnt1 & 1):
                cost += comp_penalty
            opts.append((b, cost, cnt1 & 1))
        if not opts:
            return None
        opt.append(opts)

    INF = float("inf")
    suffix = [[INF, INF] for _ in range(K + 1)]
    suffix[K][0] = 0
    for i in range(K - 1, -1, -1):
        for p in (0, 1):
            best = INF
            for (_b, cost, par) in opt[i]:
                v = cost + suffix[i + 1][p ^ par]
                if v < best:
                    best = v
            suffix[i][p] = best

    target = 1 if require_odd_total else 0
    total = suffix[0][target]
    if total == INF:
        return None

    assign = [0] * n
    need = target
    for i in range(K):
        nodes = comps[i]
        m = min(nodes)
        rem = suffix[i][need]
        pick = None
        bestx = 2
        for (b, cost, par) in opt[i]:
            if cost + suffix[i + 1][need ^ par] == rem:
                xv = b ^ rel[m]
                if xv < bestx:
                    bestx = xv
                    pick = (b, par)
        b, par = pick
        for u in nodes:
            assign[u] = b ^ rel[u]
        need ^= par

    return (total, assign)

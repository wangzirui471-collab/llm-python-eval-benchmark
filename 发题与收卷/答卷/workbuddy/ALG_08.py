def max_tree_beacon_value(
    n: int,
    edges: list[tuple[int, int]],
    vals: list[int],
    bonus: int,
) -> int:
    NEG = -(1 << 62)
    if n == 1:
        return vals[0] if vals[0] > 0 else 0  # deg 0 is even: red gives +vals[0], blue impossible

    deg = [0] * n
    for u, v in edges:
        deg[u] += 1
        deg[v] += 1
    start = [0] * (n + 1)
    for i in range(n):
        start[i + 1] = start[i] + deg[i]
    fill = start[: n + 1]  # running write cursor per node
    adj = [0] * (2 * (n - 1))
    for u, v in edges:
        adj[fill[u]] = v
        fill[u] += 1
        adj[fill[v]] = u
        fill[v] += 1

    parent = [-1] * n
    order = [0]
    seen = bytearray(n)
    seen[0] = 1
    for u in order:
        for idx in range(start[u], start[u + 1]):
            v = adj[idx]
            if not seen[v]:
                seen[v] = 1
                parent[v] = u
                order.append(v)

    A = [0] * n  # dormant, no red child yet
    B = [NEG] * n  # dormant, exactly one red child
    C = [0] * n  # red
    D = [NEG] * n  # blue with a dormant child
    E = [0] * n  # blue without a dormant child (needs dormant parent)
    for i in range(n):
        x = vals[i]
        C[i] = x if deg[i] % 2 == 0 else -x
        E[i] = 2 * x

    for i in range(n - 1, -1, -1):
        u = order[i]
        fA = A[u]
        fB = B[u]
        fC = C[u]
        fD = D[u]
        fE = E[u]
        pu = parent[u]
        for idx in range(start[u], start[u + 1]):
            v = adj[idx]
            if v == pu:
                continue
            a = A[v]
            b = B[v]
            c = C[v]
            d = D[v]
            e = E[v]
            v0_p0 = a if a >= b else b      # child dormant, parent dormant/blue
            v1_p0 = c                        # child red, parent dormant
            v2_p0 = d if d >= e else e      # child blue, parent dormant (satisfies its need)
            v0_p1 = a                        # child dormant, parent red
            v1_p1 = c + bonus                # child red, parent red
            v2_p2 = d - bonus                # child blue, parent blue (child needs own dormant child)
            t = v0_p0 if v0_p0 >= v2_p0 else v2_p0
            nB = fB + t
            alt = fA + v1_p0
            if alt > nB:
                nB = alt
            nC = fC + (v0_p1 if v0_p1 >= v1_p1 else v1_p1)
            t2 = v0_p0 if v0_p0 >= v2_p2 else v2_p2  # child dormant, parent blue == v0_p0
            nD = fD + t2
            alt = fE + v0_p0
            if alt > nD:
                nD = alt
            fA = fA + t
            fB = nB
            fC = nC
            fD = nD
            fE = fE + v2_p2
        A[u] = fA
        B[u] = fB
        C[u] = fC
        D[u] = fD
        E[u] = fE

    best = A[0]
    if B[0] > best:
        best = B[0]
    if C[0] > best:
        best = C[0]
    if D[0] > best:
        best = D[0]
    return best

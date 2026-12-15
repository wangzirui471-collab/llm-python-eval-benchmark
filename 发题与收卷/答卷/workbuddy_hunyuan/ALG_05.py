from collections import deque


def max_cycle_tax_profit(
    n: int,
    edges: list[tuple[int, int, int]],
    node_bonus: list[int],
    start: int,
) -> int | None:
    adj: list[list[tuple[int, int]]] = [[] for _ in range(n)]
    radj: list[list[int]] = [[] for _ in range(n)]
    for u, v, tax in edges:
        if 0 <= u < n and 0 <= v < n:
            adj[u].append((v, tax))
            radj[v].append(u)

    # Iterative Kosaraju, first pass: finishing order.
    visited = bytearray(n)
    order: list[int] = []
    for s in range(n):
        if visited[s]:
            continue
        visited[s] = 1
        st = [(s, 0)]
        while st:
            v, i = st[-1]
            if i < len(adj[v]):
                to = adj[v][i][0]
                st[-1] = (v, i + 1)
                if not visited[to]:
                    visited[to] = 1
                    st.append((to, 0))
            else:
                order.append(v)
                st.pop()

    comp = [-1] * n
    csize: list[int] = []
    c = 0
    for s in reversed(order):
        if comp[s] != -1:
            continue
        cnt = 0
        stack = [s]
        comp[s] = c
        while stack:
            v = stack.pop()
            cnt += 1
            for to in radj[v]:
                if comp[to] == -1:
                    comp[to] = c
                    stack.append(to)
        csize.append(cnt)
        c += 1

    is_cycle = [False] * c
    min_in_tax = [None] * c
    for u, v, tax in edges:
        if 0 <= u < n and 0 <= v < n:
            cu = comp[u]
            if cu == comp[v]:
                if u == v:
                    is_cycle[cu] = True
                cur = min_in_tax[cu]
                if cur is None or tax < cur:
                    min_in_tax[cu] = tax
    for u in range(n):
        cu = comp[u]
        if csize[cu] >= 2:
            is_cycle[cu] = True

    value = [0] * c
    for u in range(n):
        cu = comp[u]
        b = node_bonus[u]
        if is_cycle[cu]:
            if b > 0 or (u % 2 == 0 and b < 0):
                value[cu] += b
        else:
            value[cu] = b
    for cu in range(c):
        if is_cycle[cu]:
            mtax = min_in_tax[cu]
            if mtax is not None:
                if mtax & 1:
                    value[cu] -= mtax * csize[cu]
                else:
                    value[cu] += mtax

    # Minimal effective tax for each ordered pair of components.
    best_tax: dict[tuple[int, int], int] = {}
    for u, v, tax in edges:
        if not (0 <= u < n and 0 <= v < n):
            continue
        a, b = comp[u], comp[v]
        if a == b:
            continue
        p = is_cycle[a] and is_cycle[b]
        q = (u % 2) == (v % 2)
        if p and q:
            eff = tax
        elif p:
            eff = 2 * tax
        elif q:
            eff = tax // 2
        else:
            eff = tax
        key = (a, b)
        cur = best_tax.get(key)
        if cur is None or eff < cur:
            best_tax[key] = eff

    dag: list[list[tuple[int, int]]] = [[] for _ in range(c)]
    indeg = [0] * c
    for (a, b), eff in best_tax.items():
        dag[a].append((b, eff))
        indeg[b] += 1
    q = deque(i for i in range(c) if indeg[i] == 0)
    topo: list[int] = []
    while q:
        v = q.popleft()
        topo.append(v)
        for to, _ in dag[v]:
            indeg[to] -= 1
            if indeg[to] == 0:
                q.append(to)

    # dp[v]: best net gain starting at v and stopping at an isolated station.
    dp: list[int | None] = [None] * c
    for v in reversed(topo):
        base = value[v] if not is_cycle[v] else None
        best = None
        for to, eff in dag[v]:
            if dp[to] is not None:
                cand = dp[to] - eff
                if best is None or cand > best:
                    best = cand
        if best is not None:
            total = value[v] + best
            if base is None or total > base:
                base = total
        dp[v] = base
    return dp[comp[start]]

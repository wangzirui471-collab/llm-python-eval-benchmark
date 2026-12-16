from collections import deque


def max_cycle_tax_profit(
    n: int,
    edges: list[tuple[int, int, int]],
    node_bonus: list[int],
    start: int,
) -> int | None:
    adj: list[list[int]] = [[] for _ in range(n)]
    radj: list[list[int]] = [[] for _ in range(n)]
    has_self = [False] * n
    for u, v, _ in edges:
        adj[u].append(v)
        radj[v].append(u)
        if u == v:
            has_self[u] = True

    # Iterative Kosaraju
    visited = [False] * n
    order: list[int] = []
    for s in range(n):
        if visited[s]:
            continue
        stack = [(s, 0)]
        visited[s] = True
        while stack:
            u, idx = stack[-1]
            if idx < len(adj[u]):
                stack[-1] = (u, idx + 1)
                v = adj[u][idx]
                if not visited[v]:
                    visited[v] = True
                    stack.append((v, 0))
            else:
                stack.pop()
                order.append(u)

    comp = [-1] * n
    comps: list[list[int]] = []
    for s in reversed(order):
        if comp[s] != -1:
            continue
        cid = len(comps)
        nodes_in_c: list[int] = []
        q = [s]
        comp[s] = cid
        while q:
            u = q.pop()
            nodes_in_c.append(u)
            for v in radj[u]:
                if comp[v] == -1:
                    comp[v] = cid
                    q.append(v)
        comps.append(nodes_in_c)

    num_c = len(comps)
    is_ring = [len(c) >= 2 or has_self[c[0]] for c in comps]

    INF = 10**30
    min_in_tax = [INF] * num_c
    dag_edges: list[dict[int, int]] = [{} for _ in range(num_c)]

    for u, v, tax in edges:
        cu, cv = comp[u], comp[v]
        if cu == cv:
            if tax < min_in_tax[cu]:
                min_in_tax[cu] = tax
        else:
            p = is_ring[cu] and is_ring[cv]
            q = (u & 1) == (v & 1)
            if p and q:
                eff = tax
            elif p:
                eff = 2 * tax
            elif q:
                eff = tax >> 1
            else:
                eff = tax
            prev = dag_edges[cu].get(cv)
            if prev is None or eff < prev:
                dag_edges[cu][cv] = eff

    comp_val = [0] * num_c
    for cid, nodes_in_c in enumerate(comps):
        if not is_ring[cid]:
            comp_val[cid] = node_bonus[nodes_in_c[0]]
        else:
            val = 0
            for u in nodes_in_c:
                b = node_bonus[u]
                if b > 0:
                    val += b
                elif b < 0 and (u & 1) == 0:
                    val += b
            mt = min_in_tax[cid]
            if mt & 1:
                val -= mt * len(nodes_in_c)
            else:
                val += mt
            comp_val[cid] = val

    # Reachable subgraph from start_c
    start_c = comp[start]
    reachable = [False] * num_c
    q = deque([start_c])
    reachable[start_c] = True
    while q:
        u = q.popleft()
        for v in dag_edges[u]:
            if not reachable[v]:
                reachable[v] = True
                q.append(v)

    indeg = [0] * num_c
    for u in range(num_c):
        if reachable[u]:
            for v in dag_edges[u]:
                indeg[v] += 1

    NEG_INF = -10**30
    dp = [NEG_INF] * num_c
    dp[start_c] = comp_val[start_c]
    dq = deque([start_c])
    ans = NEG_INF

    while dq:
        u = dq.popleft()
        if not is_ring[u] and dp[u] > ans:
            ans = dp[u]
        for v, eff in dag_edges[u].items():
            cand = dp[u] - eff + comp_val[v]
            if cand > dp[v]:
                dp[v] = cand
            indeg[v] -= 1
            if indeg[v] == 0:
                dq.append(v)

    return None if ans == NEG_INF else ans

import heapq


def min_cost_toll_path(n: int, edges: list[tuple[int, int, int]], k: int) -> int:
    if n == 1:
        return 0
    adj = [[] for _ in range(n)]
    for u, v, w in edges:
        if 0 <= u < n and 0 <= v < n:
            adj[u].append((v, w))
    P = k + 1
    INF = float("inf")
    # (phase, last_used_pass) combos: 0=(0,0) 1=(0,1) 2=(1,0) 3=(2,0)
    dist = [INF] * (n * 4 * P)

    start = k  # node 0, combo 0, k passes
    dist[start] = 0
    pq = [(0, start)]
    push = heapq.heappush
    pop = heapq.heappop
    target_base = (n - 1) * 4 * P
    while pq:
        d, s = pop(pq)
        if d > dist[s]:
            continue
        node, r = divmod(s, 4 * P)
        combo, passes = divmod(r, P)
        if node == n - 1 and combo != 3:
            return d
        can_pass = combo != 1 and passes > 0
        for v, w in adj[node]:
            if combo == 2:
                cost = 2 * w
                ns = (v * 4 + 3) * P + passes
            elif combo == 3:
                cost = w // 2
                ns = (v * 4 + 0) * P + passes
            else:
                cost = w
                ns = (v * 4 + 2) * P + passes
            nd = d + cost
            if nd < dist[ns]:
                dist[ns] = nd
                push(pq, (nd, ns))
            if can_pass and w >= 5 and (w & 1):
                ns = (v * 4 + 1) * P + passes - 1
                nd = d + 1
                if nd < dist[ns]:
                    dist[ns] = nd
                    push(pq, (nd, ns))
    best = INF
    for passes in range(P):
        for combo in (0, 1, 2):
            d = dist[target_base + combo * P + passes]
            if d < best:
                best = d
    return -1 if best == INF else best

import heapq


def min_cost_toll_path(n: int, edges: list[tuple[int, int, int]], k: int) -> int:
    if n == 1:
        return 0

    adj = [[] for _ in range(n)]
    for u, v, w in edges:
        adj[u].append((v, w))

    P = k + 1
    INF = float("inf")
    size = n * 3 * P * 2
    dist = [INF] * size

    def sid(node, phase, passes, last):
        return (((node * 3 + phase) * P + passes) * 2) + last

    start = sid(0, 0, k, 0)
    dist[start] = 0
    pq = [(0, start)]
    target = n - 1

    while pq:
        d, s = heapq.heappop(pq)
        if d > dist[s]:
            continue
        last = s & 1
        t = s >> 1
        passes = t % P
        t //= P
        phase = t % 3
        node = t // 3

        if node == target and phase != 2:
            return d

        for v, w in adj[node]:
            # 不使用通行证
            if phase == 0:
                c = w
                np = 1
            elif phase == 1:
                c = 2 * w
                np = 2
            else:
                c = w // 2
                np = 0
            ns = sid(v, np, passes, 0)
            nd = d + c
            if nd < dist[ns]:
                dist[ns] = nd
                heapq.heappush(pq, (nd, ns))

            # 使用通行证
            if passes > 0 and last == 0 and (w % 2 == 1) and w >= 5:
                ns2 = sid(v, 0, passes - 1, 1)
                nd2 = d + 1
                if nd2 < dist[ns2]:
                    dist[ns2] = nd2
                    heapq.heappush(pq, (nd2, ns2))

    return -1

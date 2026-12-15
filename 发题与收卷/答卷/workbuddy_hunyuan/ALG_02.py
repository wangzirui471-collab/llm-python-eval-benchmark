import heapq


def min_cost_toll_path(n: int, edges: list[tuple[int, int, int]], k: int) -> int:
    if n == 1:
        return 0
    adj: list[list[tuple[int, int]]] = [[] for _ in range(n)]
    for u, v, w in edges:
        if 0 <= u < n and 0 <= v < n:
            adj[u].append((v, w))

    kp = k + 1
    total = n * 3 * kp * 2
    dist = [None] * total
    heap = []
    start = ((0 * 3 + 0) * kp + k) * 2
    dist[start] = 0
    heapq.heappush(heap, (0, 0, 0, k, 0))

    while heap:
        d, u, phase, p, lu = heapq.heappop(heap)
        idx = ((u * 3 + phase) * kp + p) * 2 + lu
        if dist[idx] != d:
            continue
        if u == n - 1 and phase != 2:
            return d
        for v, w in adj[u]:
            if phase == 0:
                cost = w
            elif phase == 1:
                cost = 2 * w
            else:
                cost = w // 2
            nd = d + cost
            ni = ((v * 3 + (phase + 1) % 3) * kp + p) * 2
            if dist[ni] is None or nd < dist[ni]:
                dist[ni] = nd
                heapq.heappush(heap, (nd, v, (phase + 1) % 3, p, 0))
            if p > 0 and lu == 0 and w >= 5 and (w & 1):
                nd2 = d + 1
                nj = ((v * 3 + 0) * kp + p - 1) * 2 + 1
                if dist[nj] is None or nd2 < dist[nj]:
                    dist[nj] = nd2
                    heapq.heappush(heap, (nd2, v, 0, p - 1, 1))
    return -1

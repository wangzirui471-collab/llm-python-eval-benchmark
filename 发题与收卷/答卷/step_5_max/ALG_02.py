from collections import deque
from heapq import heappop, heappush


def min_cost_toll_path(n: int, edges: list[tuple[int, int, int]], k: int) -> int:
    if n == 1:
        return 0
    graph = [[] for _ in range(n)]
    for u, v, w in edges:
        graph[u].append((v, w))
    start = (0, 0, k, 0)  # node, phase, passes left, previous move used pass
    dist = {start: 0}
    heap = [(0, start)]
    while heap:
        cost, state = heappop(heap)
        if cost != dist.get(state):
            continue
        u, phase, left, last_pass = state
        if u == n - 1 and phase != 2:
            return cost
        for v, w in graph[u]:
            new_phase = (phase + 1) % 3
            toll = w if phase == 0 else (2 * w if phase == 1 else w // 2)
            nxt = (v, new_phase, left, 0)
            nc = cost + toll
            if nc < dist.get(nxt, 10**100):
                dist[nxt] = nc
                heappush(heap, (nc, nxt))
            if left > 0 and not last_pass and w >= 5 and w % 2 == 1:
                nxt = (v, 0, left - 1, 1)
                nc = cost + 1
                if nc < dist.get(nxt, 10**100):
                    dist[nxt] = nc
                    heappush(heap, (nc, nxt))
    return -1

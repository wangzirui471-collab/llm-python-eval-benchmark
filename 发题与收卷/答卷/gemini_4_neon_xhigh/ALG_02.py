import heapq


def min_cost_toll_path(n: int, edges: list[tuple[int, int, int]], k: int) -> int:
    if n == 1:
        return 0

    adj: list[list[tuple[int, int]]] = [[] for _ in range(n)]
    for u, v, w in edges:
        adj[u].append((v, w))

    # state = (((u * (k + 1) + rem_k) * 3 + phase) * 2 + last_used)
    stride_u = (k + 1) * 6
    total_states = n * stride_u
    INF = 10**30
    dist = [INF] * total_states

    start_state = k * 6  # u=0, rem_k=k, phase=0, last_used=0
    dist[start_state] = 0
    pq = [(0, start_state)]

    while pq:
        d, st = heapq.heappop(pq)
        if d != dist[st]:
            continue
        last_used = st & 1
        tmp = st >> 1
        phase = tmp % 3
        tmp //= 3
        rem_k = tmp % (k + 1)
        u = tmp // (k + 1)

        if u == n - 1 and phase != 2:
            return d

        next_phase = (phase + 1) % 3
        for v, w in adj[u]:
            if phase == 0:
                cost = w
            elif phase == 1:
                cost = 2 * w
            else:
                cost = w >> 1
            nd = d + cost
            nst = ((v * (k + 1) + rem_k) * 3 + next_phase) * 2
            if nd < dist[nst]:
                dist[nst] = nd
                heapq.heappush(pq, (nd, nst))

            if rem_k > 0 and last_used == 0 and (w & 1) == 1 and w >= 5:
                nd2 = d + 1
                nst2 = ((v * (k + 1) + (rem_k - 1)) * 3) * 2 + 1
                if nd2 < dist[nst2]:
                    dist[nst2] = nd2
                    heapq.heappush(pq, (nd2, nst2))

    return -1

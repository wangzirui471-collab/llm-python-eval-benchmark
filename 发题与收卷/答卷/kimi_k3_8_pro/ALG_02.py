import heapq


def min_cost_toll_path(n: int, edges: list[tuple[int, int, int]], k: int) -> int:
    if n == 1:
        return 0
    graph = [[] for _ in range(n)]
    for u, v, w in edges:
        graph[u].append((v, w))
    start = (0, 0, k, 0)
    distances = {start: 0}
    heap = [(0, 0, 0, k, 0)]
    while heap:
        distance, node, phase, passes, last_used = heapq.heappop(heap)
        state = (node, phase, passes, last_used)
        if distance != distances.get(state):
            continue
        if node == n - 1 and phase != 2:
            return distance
        for nxt, weight in graph[node]:
            if phase == 0:
                cost = weight
            elif phase == 1:
                cost = 2 * weight
            else:
                cost = weight // 2
            new_state = (nxt, (phase + 1) % 3, passes, 0)
            new_distance = distance + cost
            if new_distance < distances.get(new_state, 10 ** 100):
                distances[new_state] = new_distance
                heapq.heappush(heap, (new_distance, nxt, new_state[1], passes, 0))
            if passes > 0 and not last_used and weight >= 5 and weight % 2 == 1:
                new_state = (nxt, 0, passes - 1, 1)
                new_distance = distance + 1
                if new_distance < distances.get(new_state, 10 ** 100):
                    distances[new_state] = new_distance
                    heapq.heappush(heap, (new_distance, nxt, 0, passes - 1, 1))
    return -1

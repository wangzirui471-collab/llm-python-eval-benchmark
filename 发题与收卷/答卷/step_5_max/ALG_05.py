from collections import deque
from heapq import heappop, heappush


def max_cycle_tax_profit(
    n: int,
    edges: list[tuple[int, int, int]],
    node_bonus: list[int],
    start: int,
) -> int | None:
    graph = [[] for _ in range(n)]
    reverse = [[] for _ in range(n)]
    for u, v, _ in edges:
        graph[u].append(v)
        reverse[v].append(u)
    visited = [False] * n
    order = []
    for root in range(n):
        if visited[root]:
            continue
        visited[root] = True
        stack = [(root, 0)]
        while stack:
            u, index = stack[-1]
            if index < len(graph[u]):
                v = graph[u][index]
                stack[-1] = (u, index + 1)
                if not visited[v]:
                    visited[v] = True
                    stack.append((v, 0))
            else:
                order.append(u)
                stack.pop()
    comp = [-1] * n
    members = []
    for root in reversed(order):
        if comp[root] != -1:
            continue
        cid = len(members)
        group = []
        comp[root] = cid
        stack = [root]
        while stack:
            u = stack.pop()
            group.append(u)
            for v in reverse[u]:
                if comp[v] == -1:
                    comp[v] = cid
                    stack.append(v)
        members.append(group)
    is_cycle = [False] * len(members)
    min_tax = [10**100] * len(members)
    for u, v, tax in edges:
        if comp[u] == comp[v]:
            is_cycle[comp[u]] = True
            if tax < min_tax[comp[u]]:
                min_tax[comp[u]] = tax
    values = []
    for cid, group in enumerate(members):
        if not is_cycle[cid]:
            values.append(node_bonus[group[0]])
            continue
        value = sum(node_bonus[u] for u in group if node_bonus[u] > 0)
        value -= sum(-node_bonus[u] for u in group if u % 2 == 0 and node_bonus[u] < 0)
        tax = min_tax[cid]
        value += -tax * len(group) if tax % 2 else tax
        values.append(value)
    condensed = [dict() for _ in members]
    indegree = [0] * len(members)
    for u, v, tax in edges:
        a, b = comp[u], comp[v]
        if a == b:
            continue
        p = is_cycle[a] and is_cycle[b]
        q = (u % 2) == (v % 2)
        if p and q:
            effective = tax
        elif p:
            effective = 2 * tax
        elif q:
            effective = tax // 2
        else:
            effective = tax
        old = condensed[a].get(b)
        if old is None or effective < old:
            if old is None:
                indegree[b] += 1
            condensed[a][b] = effective
    queue = deque(i for i, degree in enumerate(indegree) if degree == 0)
    topo = []
    while queue:
        u = queue.popleft()
        topo.append(u)
        for v in condensed[u]:
            indegree[v] -= 1
            if indegree[v] == 0:
                queue.append(v)
    neg = -10**100
    best = [neg] * len(members)
    best[comp[start]] = values[comp[start]]
    answer = None
    for u in topo:
        if best[u] == neg:
            continue
        if not is_cycle[u]:
            answer = best[u] if answer is None else max(answer, best[u])
        for v, tax in condensed[u].items():
            candidate = best[u] - tax + values[v]
            if candidate > best[v]:
                best[v] = candidate
    return answer

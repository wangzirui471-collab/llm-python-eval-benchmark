def max_cycle_tax_profit(
    n: int,
    edges: list[tuple[int, int, int]],
    node_bonus: list[int],
    start: int,
) -> int | None:
    graph = [[] for _ in range(n)]
    reverse = [[] for _ in range(n)]
    for u, v, tax in edges:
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
            node, edge_index = stack[-1]
            if edge_index < len(graph[node]):
                nxt = graph[node][edge_index]
                stack[-1] = (node, edge_index + 1)
                if not visited[nxt]:
                    visited[nxt] = True
                    stack.append((nxt, 0))
            else:
                order.append(node)
                stack.pop()
    component = [-1] * n
    members = []
    for root in reversed(order):
        if component[root] != -1:
            continue
        cid = len(members)
        group = []
        component[root] = cid
        stack = [root]
        while stack:
            node = stack.pop()
            group.append(node)
            for nxt in reverse[node]:
                if component[nxt] == -1:
                    component[nxt] = cid
                    stack.append(nxt)
        members.append(group)
    count = len(members)
    cyclic = [len(group) >= 2 for group in members]
    min_internal = [None] * count
    for u, v, tax in edges:
        a, b = component[u], component[v]
        if a == b:
            if u == v:
                cyclic[a] = True
            if min_internal[a] is None or tax < min_internal[a]:
                min_internal[a] = tax
    values = [0] * count
    for cid, group in enumerate(members):
        if not cyclic[cid]:
            values[cid] = node_bonus[group[0]]
            continue
        total = 0
        for u in group:
            bonus = node_bonus[u]
            if bonus > 0 or (bonus < 0 and u % 2 == 0):
                total += bonus
        minimum = min_internal[cid]
        if minimum % 2:
            total -= minimum * len(group)
        else:
            total += minimum
        values[cid] = total
    dag_edges = {}
    adjacency = [[] for _ in range(count)]
    indegree = [0] * count
    for u, v, tax in edges:
        a, b = component[u], component[v]
        if a == b:
            continue
        both_cycles = cyclic[a] and cyclic[b]
        same_parity = u % 2 == v % 2
        if both_cycles and not same_parity:
            effective = 2 * tax
        elif same_parity and not both_cycles:
            effective = tax // 2
        else:
            effective = tax
        key = (a, b)
        if key not in dag_edges or effective < dag_edges[key]:
            dag_edges[key] = effective
    for (a, b), tax in dag_edges.items():
        adjacency[a].append((b, tax))
        indegree[b] += 1
    queue = [i for i in range(count) if indegree[i] == 0]
    head = 0
    while head < len(queue):
        a = queue[head]
        head += 1
        for b, _ in adjacency[a]:
            indegree[b] -= 1
            if indegree[b] == 0:
                queue.append(b)
    neg = -10 ** 100
    dp = [neg] * count
    source = component[start]
    dp[source] = values[source]
    answer = values[source] if not cyclic[source] else None
    for a in queue:
        if dp[a] == neg:
            continue
        for b, tax in adjacency[a]:
            candidate = dp[a] - tax + values[b]
            if candidate > dp[b]:
                dp[b] = candidate
            if not cyclic[b] and (answer is None or candidate > answer):
                answer = candidate
    return answer

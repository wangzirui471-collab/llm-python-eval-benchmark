def max_tree_beacon_value(
    n: int,
    edges: list[tuple[int, int]],
    vals: list[int],
    bonus: int,
) -> int:
    graph = [[] for _ in range(n)]
    for u, v in edges:
        graph[u].append(v)
        graph[v].append(u)
    parent = [-2] * n
    parent[0] = -1
    order = [0]
    for node in order:
        for nxt in graph[node]:
            if nxt == parent[node]:
                continue
            parent[nxt] = node
            order.append(nxt)
    neg = float("-inf")
    dp = [None] * n

    def combine(node, node_state, parent_state):
        degree = len(graph[node])
        if node_state == 0:
            own = 0
        elif node_state == 1:
            own = vals[node] if degree % 2 == 0 else -vals[node]
        else:
            own = 2 * vals[node]
        if parent_state >= 0:
            if {parent_state, node_state} == {1, 2}:
                return neg
            if parent_state == node_state == 1:
                own += bonus
            elif parent_state == node_state == 2:
                own -= bonus
        ways = [[neg, neg] for _ in range(3)]
        ways[0][0] = own
        for child in graph[node]:
            if child == parent[node]:
                continue
            new_ways = [[neg, neg] for _ in range(3)]
            for red_count in range(3):
                for has_sleeping in range(2):
                    base = ways[red_count][has_sleeping]
                    if base == neg:
                        continue
                    for child_state in range(3):
                        child_value = dp[child][child_state][node_state]
                        if child_value == neg:
                            continue
                        next_red = min(2, red_count + (child_state == 1))
                        next_sleeping = has_sleeping or child_state == 0
                        candidate = base + child_value
                        if candidate > new_ways[next_red][next_sleeping]:
                            new_ways[next_red][next_sleeping] = candidate
            ways = new_ways
        answer = neg
        for red_count in range(3):
            for has_sleeping in range(2):
                value = ways[red_count][has_sleeping]
                if value == neg:
                    continue
                if node_state == 0:
                    allowance = 1 - (parent_state == 1)
                    if red_count > allowance:
                        continue
                elif node_state == 2 and parent_state != 0 and not has_sleeping:
                    continue
                answer = max(answer, value)
        return answer

    root_answer = neg
    for node in reversed(order):
        states = [[neg, neg, neg] for _ in range(3)]
        if node == 0:
            for state in range(3):
                root_answer = max(root_answer, combine(node, state, -1))
        else:
            for state in range(3):
                for parent_state in range(3):
                    states[state][parent_state] = combine(node, state, parent_state)
        dp[node] = states
    return int(root_answer)

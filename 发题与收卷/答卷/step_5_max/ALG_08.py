from collections import deque
from heapq import heappop, heappush


def max_tree_beacon_value(
    n: int,
    edges: list[tuple[int, int]],
    vals: list[int],
    bonus: int,
) -> int:
    graph = [[] for _ in range(n)]
    degree = [0] * n
    for u, v in edges:
        graph[u].append(v)
        graph[v].append(u)
        degree[u] += 1
        degree[v] += 1
    parent = [-1] * n
    order = [0]
    parent[0] = -2
    for u in order:
        for v in graph[u]:
            if parent[v] == -1:
                parent[v] = u
                order.append(v)
    neg = -10**100
    # dp0: red-child count 0/1; dp1: red; dp2: has a sleeping child bool.
    dp0 = [[neg, neg] for _ in range(n)]
    dp1 = [neg] * n
    dp2 = [[neg, neg] for _ in range(n)]

    def child_options(child, parent_state):
        options = []
        for red_count in (0, 1):
            value = dp0[child][red_count]
            if value != neg and not (parent_state == 1 and red_count == 1):
                options.append((0, value))
        if dp1[child] != neg and parent_state != 2:
            options.append((1, dp1[child] + (bonus if parent_state == 1 else 0)))
        for has_sleep in (0, 1):
            value = dp2[child][has_sleep]
            if value != neg and parent_state != 1 and (has_sleep or parent_state == 0):
                options.append((2, value - (bonus if parent_state == 2 else 0)))
        return options

    for u in reversed(order):
        own_red = vals[u] if degree[u] % 2 == 0 else -vals[u]
        zero = [0, neg]
        red = own_red
        blue = [0, neg]
        for v in graph[u]:
            if parent[v] != u:
                continue
            new_zero = [neg, neg]
            for used in (0, 1):
                if zero[used] == neg:
                    continue
                for child_state, value in child_options(v, 0):
                    if child_state == 1:
                        if used == 0:
                            new_zero[1] = max(new_zero[1], zero[used] + value)
                    else:
                        new_zero[used] = max(new_zero[used], zero[used] + value)
            zero = new_zero
            new_red = neg
            for child_state, value in child_options(v, 1):
                new_red = max(new_red, red + value)
            red = new_red
            new_blue = [neg, neg]
            for has_sleep in (0, 1):
                if blue[has_sleep] == neg:
                    continue
                for child_state, value in child_options(v, 2):
                    new_blue[has_sleep or child_state == 0] = max(
                        new_blue[has_sleep or child_state == 0], blue[has_sleep] + value)
            blue = new_blue
        dp0[u] = zero
        dp1[u] = red
        dp2[u] = [blue[0], blue[1] + 2 * vals[u]]
        # The second blue state already includes node value; first must too.
        if blue[0] != neg:
            dp2[u][0] = blue[0] + 2 * vals[u]
    return max(dp0[0][0], dp0[0][1], dp1[0], dp2[0][1])

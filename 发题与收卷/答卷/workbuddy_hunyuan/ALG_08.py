from collections import deque


def max_tree_beacon_value(
    n: int,
    edges: list[tuple[int, int]],
    vals: list[int],
    bonus: int,
) -> int:
    adj: list[list[int]] = [[] for _ in range(n)]
    deg = [0] * n
    for u, v in edges:
        adj[u].append(v)
        adj[v].append(u)
        deg[u] += 1
        deg[v] += 1

    parent = [-1] * n
    children: list[list[int]] = [[] for _ in range(n)]
    order = []
    q = deque([0])
    parent[0] = -2
    while q:
        u = q.popleft()
        order.append(u)
        for v in adj[u]:
            if parent[v] == -1:
                parent[v] = u
                children[u].append(v)
                q.append(v)

    NEG = -(10 ** 30)
    dp: list[list[int]] = [[NEG] * 5 for _ in range(n)]

    for u in reversed(order):
        ch = children[u]
        red_self = vals[u] if deg[u] % 2 == 0 else -vals[u]
        blue_self = 2 * vals[u]

        sum_other = 0
        max_red_delta = NEG
        sum_red_choice = 0
        sum_non = 0
        sum_max_choice = 0
        max_sleep_delta = NEG
        for v in ch:
            d = dp[v]
            c0, c1, c2, c3, c4 = d
            bo = c0
            if c1 > bo:
                bo = c1
            if c3 > bo:
                bo = c3
            if c4 > bo:
                bo = c4
            sum_other += bo
            rdelta = c2 - bo
            if rdelta > max_red_delta:
                max_red_delta = rdelta
            cr = c2 + bonus
            sum_red_choice += c0 if c0 > cr else cr
            non = c3 - bonus
            sleep = c0 if c0 > c1 else c1
            sum_non += non
            mx = non if non > sleep else sleep
            sum_max_choice += mx
            sdelta = sleep - mx
            if sdelta > max_sleep_delta:
                max_sleep_delta = sdelta
        d = dp[u]
        d[0] = sum_other
        d[1] = sum_other + max_red_delta
        d[2] = red_self + sum_red_choice
        d[3] = blue_self + sum_max_choice + max_sleep_delta
        d[4] = blue_self + sum_non

    root = dp[0]
    ans = root[0]
    for t in (1, 2, 3):
        if root[t] > ans:
            ans = root[t]
    return ans

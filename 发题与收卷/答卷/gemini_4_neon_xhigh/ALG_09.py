from collections import deque


def solve_switch_network(
    n: int,
    costs: list[tuple[int, int]],
    constraints: list[tuple],
    comp_penalty: int,
    require_odd_total: bool,
) -> tuple[int, list[int]] | None:
    if n == 0:
        return None if require_odd_total else (0, [])

    fixed = [-1] * n
    adj: list[list[tuple[int, int]]] = [[] for _ in range(n)]
    for c in constraints:
        kind = c[0]
        if kind == "FIX":
            u, val = c[1], c[2]
            if fixed[u] != -1 and fixed[u] != val:
                return None
            fixed[u] = val
        elif kind == "EQ":
            u, v = c[1], c[2]
            adj[u].append((v, 0))
            adj[v].append((u, 0))
        elif kind == "NEQ":
            u, v = c[1], c[2]
            adj[u].append((v, 1))
            adj[v].append((u, 1))
        elif kind == "PARITY_LOCK":
            u, v = c[1], c[2]
            diff = (u ^ v) & 1
            adj[u].append((v, diff))
            adj[v].append((u, diff))

    color = [-1] * n
    comps: list[tuple[int, list[int], list[tuple[int, int, int]]]] = []

    for start in range(n):
        if color[start] != -1:
            continue
        q = deque([start])
        color[start] = 0
        nodes: list[int] = []
        while q:
            u = q.popleft()
            nodes.append(u)
            cu = color[u]
            for v, diff in adj[u]:
                want = cu ^ diff
                if color[v] == -1:
                    color[v] = want
                    q.append(v)
                elif color[v] != want:
                    return None

        # start is the smallest node in this component
        options: list[tuple[int, int, int]] = []  # (anchor_val, total_cost, parity)
        for anchor_val in (0, 1):
            ok = True
            c_sum = 0
            ones = 0
            for u in nodes:
                val = color[u] ^ anchor_val
                if fixed[u] != -1 and fixed[u] != val:
                    ok = False
                    break
                c_sum += costs[u][val]
                ones += val
            if ok:
                p = ones & 1
                if len(nodes) >= 2 and p == 1:
                    c_sum += comp_penalty
                options.append((anchor_val, c_sum, p))
        if not options:
            return None
        comps.append((start, nodes, options))

    k = len(comps)
    INF = 10**30
    suf = [[INF, INF] for _ in range(k + 1)]
    suf[k][0] = 0

    for i in range(k - 1, -1, -1):
        opts = comps[i][2]
        for _, cost_i, p_i in opts:
            for p_next in (0, 1):
                if suf[i + 1][p_next] < INF:
                    tot = cost_i + suf[i + 1][p_next]
                    np = p_i ^ p_next
                    if tot < suf[i][np]:
                        suf[i][np] = tot

    need = 1 if require_odd_total else 0
    if suf[0][need] >= INF:
        return None

    ans = [0] * n
    cur_need = need
    for i in range(k):
        _, nodes, opts = comps[i]
        # opts is already ordered with anchor_val=0 before anchor_val=1
        chosen = None
        for anchor_val, cost_i, p_i in opts:
            rem_need = cur_need ^ p_i
            if suf[i + 1][rem_need] < INF and cost_i + suf[i + 1][rem_need] == suf[i][cur_need]:
                chosen = (anchor_val, p_i)
                break
        anchor_val, p_i = chosen
        for u in nodes:
            ans[u] = color[u] ^ anchor_val
        cur_need ^= p_i

    return suf[0][need], ans

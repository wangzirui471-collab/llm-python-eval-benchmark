def max_tree_beacon_value(
    n: int,
    edges: list[tuple[int, int]],
    vals: list[int],
    bonus: int,
) -> int:
    if n <= 0:
        return 0

    deg = [0] * n
    adj = [[] for _ in range(n)]
    for u, v in edges:
        adj[u].append(v)
        adj[v].append(u)
        deg[u] += 1
        deg[v] += 1

    parent = [-1] * n
    parent[0] = -2
    order = [0]
    idx = 0
    while idx < len(order):
        u = order[idx]
        idx += 1
        for v in adj[u]:
            if parent[v] == -1:
                parent[v] = u
                order.append(v)

    NEG = float("-inf")
    # 状态：0 休眠且尚无红子；1 休眠且已有 1 个红子；2 红塔；
    #       3 蓝塔且尚无休眠子；4 蓝塔且已有休眠子
    dp = [None] * n

    for u in reversed(order):
        g0 = 0
        g1 = NEG
        g2 = vals[u] if deg[u] % 2 == 0 else -vals[u]
        g3 = 2 * vals[u]
        g4 = NEG

        for v in adj[u]:
            if parent[v] != u:
                continue
            d = dp[v]
            vD0, vD1, vR, vB3, vB4 = d[0], d[1], d[2], d[3], d[4]

            ng0 = NEG
            ng1 = NEG
            ng2 = NEG
            ng3 = NEG
            ng4 = NEG

            # 休眠（无红子）可接：休眠子 / 蓝子
            b = vD0
            if vD1 > b:
                b = vD1
            if vB3 > b:
                b = vB3
            if vB4 > b:
                b = vB4
            if g0 > NEG and b > NEG:
                ng0 = g0 + b

            # 休眠（已有 1 红子）只能再接休眠子 / 蓝子
            if g1 > NEG and b > NEG:
                ng1 = g1 + b
            if g0 > NEG and vR > NEG:
                c = g0 + vR
                if c > ng1:
                    ng1 = c

            # 红塔只能接休眠子（无红子）或红子
            b = NEG
            if vD0 > NEG:
                b = vD0
            if vR > NEG:
                c = vR + bonus
                if c > b:
                    b = c
            if g2 > NEG and b > NEG:
                ng2 = g2 + b

            # 蓝塔（尚无休眠子）只能接蓝子（该蓝子必须自带休眠邻居）
            if g3 > NEG and vB4 > NEG:
                ng3 = g3 + vB4 - bonus

            # 蓝塔（已有休眠子）
            b = NEG
            if vD0 > NEG:
                b = vD0
            if vD1 > NEG and vD1 > b:
                b = vD1
            if vB4 > NEG:
                c = vB4 - bonus
                if c > b:
                    b = c
            if g4 > NEG and b > NEG:
                ng4 = g4 + b

            # 蓝塔由“尚无休眠子”转为“已有休眠子”
            if g3 > NEG:
                b2 = NEG
                if vD0 > NEG:
                    b2 = vD0
                if vD1 > NEG and vD1 > b2:
                    b2 = vD1
                if b2 > NEG:
                    c = g3 + b2
                    if c > ng4:
                        ng4 = c

            g0, g1, g2, g3, g4 = ng0, ng1, ng2, ng3, ng4

        dp[u] = (g0, g1, g2, g3, g4)

    r = dp[0]
    best = r[0]
    if r[1] > best:
        best = r[1]
    if r[2] > best:
        best = r[2]
    if r[4] > best:
        best = r[4]
    return best

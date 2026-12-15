def solve_switch_network(
    n: int,
    costs: list[tuple[int, int]],
    constraints: list[tuple],
    comp_penalty: int,
    require_odd_total: bool,
) -> tuple[int, list[int]] | None:
    if n == 0:
        return None if require_odd_total else (0, [])
    parent = list(range(n))
    size = [1] * n
    xor_to_parent = [0] * n

    def find(node):
        path = []
        current = node
        parity = 0
        while parent[current] != current:
            path.append(current)
            parity ^= xor_to_parent[current]
            current = parent[current]
        root = current
        result = parity
        remaining = parity
        for item in path:
            edge_parity = xor_to_parent[item]
            parent[item] = root
            xor_to_parent[item] = remaining
            remaining ^= edge_parity
        return root, result

    def union(u, v, parity):
        ru, pu = find(u)
        rv, pv = find(v)
        if ru == rv:
            return (pu ^ pv) == parity
        if size[ru] > size[rv]:
            ru, rv = rv, ru
            pu, pv = pv, pu
        parent[ru] = rv
        xor_to_parent[ru] = pu ^ pv ^ parity
        size[rv] += size[ru]
        return True

    fixed = {}
    for constraint in constraints:
        kind = constraint[0]
        if kind == "FIX":
            _, node, value = constraint
            if node in fixed and fixed[node] != value:
                return None
            fixed[node] = value
            continue
        _, u, v = constraint
        if kind == "EQ":
            parity = 0
        elif kind == "NEQ":
            parity = 1
        elif kind == "PARITY_LOCK":
            parity = (u ^ v) & 1
        else:
            return None
        if not union(u, v, parity):
            return None
    groups = {}
    for node in range(n):
        root, base = find(node)
        groups.setdefault(root, []).append((node, base))
    components = []
    for nodes in groups.values():
        nodes.sort()
        forced_flip = None
        invalid = False
        for node, base in nodes:
            if node in fixed:
                needed = fixed[node] ^ base
                if forced_flip is not None and forced_flip != needed:
                    invalid = True
                    break
                forced_flip = needed
        if invalid:
            return None
        flips = (0, 1) if forced_flip is None else (forced_flip,)
        options = []
        component_size = len(nodes)
        for flip in flips:
            total_cost = 0
            ones = 0
            for node, base in nodes:
                bit = base ^ flip
                total_cost += costs[node][bit]
                ones += bit
            if component_size >= 2 and ones % 2:
                total_cost += comp_penalty
            options.append((total_cost, ones % 2, flip, nodes[0][1] ^ flip))
        options.sort(key=lambda option: option[3])
        if not options:
            return None
        components.append((nodes[0][0], nodes, options))
    components.sort(key=lambda component: component[0])
    count = len(components)
    inf = float("inf")
    suffix = [[inf, inf] for _ in range(count + 1)]
    suffix[count][0] = 0
    for i in range(count - 1, -1, -1):
        for parity in (0, 1):
            best = inf
            for cost, ones_parity, _, _ in components[i][2]:
                candidate = cost + suffix[i + 1][parity ^ ones_parity]
                if candidate < best:
                    best = candidate
            suffix[i][parity] = best
    required = 1 if require_odd_total else 0
    if suffix[0][required] == inf:
        return None
    assignment = [0] * n
    parity = required
    for i, (_, nodes, options) in enumerate(components):
        target = suffix[i][parity]
        for cost, ones_parity, flip, _ in options:
            next_parity = parity ^ ones_parity
            if cost + suffix[i + 1][next_parity] != target:
                continue
            for node, base in nodes:
                assignment[node] = base ^ flip
            parity = next_parity
            break
    return int(suffix[0][required]), assignment

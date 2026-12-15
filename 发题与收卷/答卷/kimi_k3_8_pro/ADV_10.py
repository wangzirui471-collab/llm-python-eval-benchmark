import heapq


def simulate_gc_cycle(root_ids: set[str], nodes: dict[str, dict]) -> dict:
    valid_ids = set(nodes)
    roots = set(root_ids) & valid_ids
    alive = set(valid_ids)
    edges = {
        node_id: [
            target
            for target in nodes[node_id].get("refs", [])
            if target in valid_ids
        ]
        for node_id in valid_ids
    }

    def has_finalizer(node_id):
        return bool(nodes[node_id].get("finalizer", False))

    refcount = {node_id: 0 for node_id in valid_ids}
    for node_id in valid_ids:
        for target in edges[node_id]:
            refcount[target] += 1
    for root in roots:
        refcount[root] += 1

    heap = [node_id for node_id in valid_ids if refcount[node_id] == 0]
    heapq.heapify(heap)
    freed = []

    while heap:
        node_id = heapq.heappop(heap)
        if node_id not in alive or refcount[node_id] != 0:
            continue
        alive.remove(node_id)
        freed.append(
            {
                "id": node_id,
                "phase": "refcount",
                "finalizer": has_finalizer(node_id),
            }
        )
        for target in edges[node_id]:
            if target in alive:
                refcount[target] -= 1
                if refcount[target] == 0:
                    heapq.heappush(heap, target)

    reachable = set()
    stack = list(roots)
    while stack:
        node_id = stack.pop()
        if node_id in reachable or node_id not in alive:
            continue
        reachable.add(node_id)
        for target in edges[node_id]:
            if target in alive and target not in reachable:
                stack.append(target)

    garbage = alive - reachable
    triggers = [
        node_id
        for node_id in garbage
        if has_finalizer(node_id) and bool(nodes[node_id].get("resurrect", False))
    ]
    rescued = set()
    for trigger in triggers:
        seen = set()
        pending = [trigger]
        while pending:
            node_id = pending.pop()
            if node_id in seen:
                continue
            seen.add(node_id)
            for target in edges[node_id]:
                if target in garbage and target not in seen:
                    pending.append(target)
        rescued |= seen

    for node_id in sorted(garbage - rescued):
        alive.remove(node_id)
        freed.append(
            {
                "id": node_id,
                "phase": "gc",
                "finalizer": has_finalizer(node_id),
            }
        )

    return {
        "alive": sorted(alive),
        "freed": freed,
        "rescued": sorted(rescued),
        "roots_after": sorted(roots | set(triggers)),
    }

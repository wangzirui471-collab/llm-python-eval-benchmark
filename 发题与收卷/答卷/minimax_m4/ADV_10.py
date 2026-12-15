import heapq


def simulate_gc_cycle(root_ids: set[str], nodes: dict[str, dict]) -> dict:
    alive = set(nodes.keys())

    rc = {i: 0 for i in alive}
    for _i, nd in nodes.items():
        for t in (nd.get("refs") or []):
            if t in rc:
                rc[t] += 1
    for r in root_ids:
        if r in rc:
            rc[r] += 1

    freed = []

    heap = [i for i in alive if rc[i] == 0]
    heapq.heapify(heap)

    while heap:
        i = heapq.heappop(heap)
        if i not in alive or rc[i] != 0:
            continue
        alive.discard(i)
        freed.append({"id": i, "phase": "refcount",
                      "finalizer": bool(nodes[i].get("finalizer", False))})
        for t in (nodes[i].get("refs") or []):
            if t in alive:
                rc[t] -= 1
                if rc[t] == 0:
                    heapq.heappush(heap, t)

    valid_roots = [r for r in root_ids if r in nodes]
    roots_alive = [r for r in valid_roots if r in alive]

    reach = set()
    stack = list(roots_alive)
    while stack:
        u = stack.pop()
        if u in reach or u not in alive:
            continue
        reach.add(u)
        for t in (nodes[u].get("refs") or []):
            if t in alive and t not in reach:
                stack.append(t)

    garbage = alive - reach

    triggers = [i for i in garbage
                if nodes[i].get("finalizer") and nodes[i].get("resurrect")]

    rescued = set()
    for tr in triggers:
        st = [tr]
        seen = set()
        while st:
            u = st.pop()
            if u in seen or u not in garbage:
                continue
            seen.add(u)
            for t in (nodes[u].get("refs") or []):
                if t in garbage and t not in seen:
                    st.append(t)
        rescued |= seen

    to_free = sorted(garbage - rescued)
    for i in to_free:
        freed.append({"id": i, "phase": "gc",
                      "finalizer": bool(nodes[i].get("finalizer", False))})

    final_alive = alive - set(to_free)
    roots_after = sorted(set(valid_roots) | set(triggers))

    return {
        "alive": sorted(final_alive),
        "freed": freed,
        "rescued": sorted(rescued),
        "roots_after": roots_after,
    }

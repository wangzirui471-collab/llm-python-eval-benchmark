import asyncio
from collections import deque
from concurrent.futures import ThreadPoolExecutor
import heapq
import re
import socket
import struct
import threading
import weakref


def simulate_gc_cycle(root_ids: set[str], nodes: dict[str, dict]) -> dict:
    alive = set(nodes)
    roots = {root for root in root_ids if root in nodes}
    outgoing = {key: [target for target in record.get("refs", []) if target in nodes]
                for key, record in nodes.items()}
    refcount = {key: 0 for key in nodes}
    for targets in outgoing.values():
        for target in targets:
            refcount[target] += 1
    for root in roots:
        refcount[root] += 1
    heap = [key for key in nodes if refcount[key] == 0]
    heapq.heapify(heap)
    freed = []
    while heap:
        key = heapq.heappop(heap)
        if key not in alive:
            continue
        alive.remove(key)
        freed.append({"id": key, "phase": "refcount",
                      "finalizer": bool(nodes[key].get("finalizer", False))})
        for target in outgoing[key]:
            if target in alive:
                refcount[target] -= 1
                if refcount[target] == 0:
                    heapq.heappush(heap, target)
    reachable = set(roots)
    stack = list(roots)
    while stack:
        key = stack.pop()
        for target in outgoing[key]:
            if target in alive and target not in reachable:
                reachable.add(target)
                stack.append(target)
    garbage = alive - reachable
    triggers = {key for key in garbage if nodes[key].get("finalizer", False)
                and nodes[key].get("resurrect", False)}
    rescued = set()
    stack = list(triggers)
    while stack:
        key = stack.pop()
        if key in rescued:
            continue
        rescued.add(key)
        for target in outgoing[key]:
            if target in garbage and target not in rescued:
                stack.append(target)
    for key in sorted(garbage - rescued):
        freed.append({"id": key, "phase": "gc",
                      "finalizer": bool(nodes[key].get("finalizer", False))})
        alive.remove(key)
    return {"alive": sorted(alive), "freed": freed, "rescued": sorted(rescued),
            "roots_after": sorted(roots | triggers)}

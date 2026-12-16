from collections import deque
from copy import deepcopy
from decimal import Decimal, ROUND_HALF_UP, localcontext
import hashlib
import heapq


def schedule_cron_jobs_legacy(jobs: list[dict], attempts_outcomes: dict[str, list[bool]],
                              max_global_ticks: int) -> dict:
    specs = {}
    for raw in jobs:
        if not isinstance(raw, dict):
            continue
        job_id = str(raw.get("id", "")).strip()
        if not job_id or job_id in specs:
            continue
        try:
            retries = max(0, int(raw.get("max_retries", 0)))
        except (TypeError, ValueError):
            retries = 0
        try:
            priority = int(raw.get("priority", 0))
        except (TypeError, ValueError):
            priority = 0
        dependencies = []
        for raw_dep in raw.get("deps", []) or []:
            if isinstance(raw_dep, str):
                dep_id, mode = raw_dep.strip(), "HARD"
            elif isinstance(raw_dep, dict):
                dep_id = str(raw_dep.get("id", "")).strip()
                mode = str(raw_dep.get("mode", "HARD")).strip().upper()
                if mode not in ("HARD", "SOFT"):
                    mode = "HARD"
            else:
                continue
            if dep_id:
                dependencies.append((dep_id, mode))
        specs[job_id] = {"retries": retries, "priority": priority, "deps": dependencies}
    state = {job_id: "PENDING" for job_id in specs}
    attempts = {job_id: 0 for job_id in specs}
    reverse = {job_id: [] for job_id in specs}
    remaining = {}
    for job_id, spec in specs.items():
        remaining[job_id] = len(spec["deps"])
        for dep_id, mode in spec["deps"]:
            reverse.setdefault(dep_id, []).append((job_id, mode))
    ready = [(-spec["priority"], job_id) for job_id, spec in specs.items() if remaining[job_id] == 0]
    heapq.heapify(ready)
    history = []
    tick = 0
    terminal = {"COMPLETED", "FAILED", "SKIPPED"}

    def skip_cascade(job_id):
        queue = deque([job_id])
        while queue:
            current = queue.popleft()
            for child, mode in reverse.get(current, []):
                if mode == "HARD" and state.get(child) in ("PENDING", "RETRYING"):
                    state[child] = "SKIPPED"
                    queue.append(child)

    def notify_terminal(job_id):
        for child, mode in reverse.get(job_id, []):
            if state.get(child) not in ("PENDING", "RETRYING"):
                continue
            if mode == "HARD" and state[job_id] != "COMPLETED":
                state[child] = "SKIPPED"
                skip_cascade(child)
                continue
            remaining[child] -= 1
            if remaining[child] == 0:
                heapq.heappush(ready, (-specs[child]["priority"], child))

    while tick < max(0, int(max_global_ticks)) and ready:
        _, job_id = heapq.heappop(ready)
        if state[job_id] not in ("PENDING", "RETRYING"):
            continue
        tick += 1
        index = attempts[job_id]
        attempts[job_id] += 1
        outcomes = attempts_outcomes.get(job_id, [])
        success = bool(outcomes[index]) if index < len(outcomes) else False
        history.append((tick, job_id, "OK" if success else "FAIL"))
        if success:
            state[job_id] = "COMPLETED"
            notify_terminal(job_id)
        elif attempts[job_id] <= specs[job_id]["retries"]:
            state[job_id] = "RETRYING"
            heapq.heappush(ready, (-specs[job_id]["priority"], job_id))
        else:
            state[job_id] = "FAILED"
            notify_terminal(job_id)
    return {"completed": sorted(job_id for job_id in state if state[job_id] == "COMPLETED"),
            "failed": sorted(job_id for job_id in state if state[job_id] == "FAILED"),
            "skipped": sorted(job_id for job_id in state if state[job_id] == "SKIPPED"),
            "history": history, "total_ticks": tick}

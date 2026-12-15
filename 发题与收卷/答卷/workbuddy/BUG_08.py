class _LegacyWorkflowEngine:
    def __init__(self, job_specs, outcomes, max_ticks):
        self.specs = {}
        self.outcomes = outcomes or {}
        self.max_ticks = max(0, int(max_ticks))
        self.state = {}
        self.attempts_used = {}
        self.deps_of = {}
        self.rev_deps = {}
        self.history = []
        self.tick = 0
        self._load_specs(job_specs)

    def _parse_dep(self, raw_dep):
        if isinstance(raw_dep, str):
            return (raw_dep.strip(), "HARD")
        if isinstance(raw_dep, dict):
            did = str(raw_dep.get("id", "")).strip()
            mode = str(raw_dep.get("mode", "HARD")).strip().upper()
            if mode not in ("HARD", "SOFT"):
                mode = "HARD"
            return (did, mode)
        return ("", "HARD")

    def _load_specs(self, job_specs):
        for raw in job_specs:
            jid = str(raw.get("id", "")).strip()
            if not jid:
                continue
            try:
                mr = max(0, int(raw.get("max_retries", 0)))
            except (TypeError, ValueError):
                mr = 0
            try:
                prio = int(raw.get("priority", 0))
            except (TypeError, ValueError):
                prio = 0
            parsed_deps = []
            for d in raw.get("deps", []) or []:
                did, mode = self._parse_dep(d)
                if did:
                    parsed_deps.append((did, mode))
                    self.rev_deps.setdefault(did, []).append((jid, mode))
            self.specs[jid] = {
                "id": jid,
                "max_retries": mr,
                "priority": prio,
            }
            self.deps_of[jid] = parsed_deps
            self.state[jid] = "PENDING"
            self.attempts_used[jid] = 0

    def _cascade_skip_downstream(self, failed_id):
        # Only HARD edges propagate a skip. SOFT dependencies never cause a
        # downstream job to be skipped when their prerequisite fails/ends.
        queue = [failed_id]
        visited = set()
        while queue:
            cur = queue.pop(0)
            if cur in visited:
                continue
            visited.add(cur)
            for child_id, mode in self.rev_deps.get(cur, []):
                if mode != "HARD":
                    continue
                if self.state.get(child_id) in ("PENDING", "RETRYING"):
                    self.state[child_id] = "SKIPPED"
                    queue.append(child_id)

    def _propagate_all_skips(self):
        # A job is skipped only when one of its HARD dependencies has reached a
        # failure terminal state (FAILED/SKIPPED). SOFT dependencies are ignored
        # here entirely -- their terminal state merely unblocks the job.
        changed = True
        while changed:
            changed = False
            for jid, deps in self.deps_of.items():
                if self.state[jid] not in ("PENDING", "RETRYING"):
                    continue
                for did, mode in deps:
                    if mode != "HARD":
                        continue
                    d_state = self.state.get(did)
                    if d_state in ("FAILED", "SKIPPED"):
                        self.state[jid] = "SKIPPED"
                        changed = True
                        break

    def _is_job_ready(self, jid):
        st = self.state[jid]
        if st not in ("PENDING", "RETRYING"):
            return False
        for did, mode in self.deps_of[jid]:
            if did not in self.state:
                return False
            dst = self.state[did]
            if mode == "HARD":
                if dst != "COMPLETED":
                    return False
            else:
                if dst not in ("COMPLETED", "FAILED", "SKIPPED"):
                    return False
        return True

    def _pick_next_ready(self):
        candidates = []
        for jid in self.specs:
            if self._is_job_ready(jid):
                candidates.append((-self.specs[jid]["priority"], jid))
        if not candidates:
            return None
        candidates.sort()
        return candidates[0][1]

    def _execute_one_attempt(self, jid):
        idx = self.attempts_used[jid]
        self.attempts_used[jid] = idx + 1
        self.tick += 1
        outcomes_list = self.outcomes.get(jid, [])
        ok = bool(outcomes_list[idx]) if idx < len(outcomes_list) else False
        if ok:
            self.state[jid] = "COMPLETED"
            self.history.append((self.tick, jid, "OK"))
            return
        self.history.append((self.tick, jid, "FAIL"))
        # A failed attempt while retries remain keeps the job in RETRYING:
        # it is NOT terminal, so downstream HARD-dependent jobs must stay
        # pending. Only a truly terminal FAILED triggers skip propagation.
        if self.attempts_used[jid] <= self.specs[jid]["max_retries"]:
            self.state[jid] = "RETRYING"
        else:
            self.state[jid] = "FAILED"
            self._cascade_skip_downstream(jid)
            self._propagate_all_skips()

    def run(self):
        while self.tick < self.max_ticks:
            self._propagate_all_skips()
            nxt = self._pick_next_ready()
            if nxt is None:
                break
            self._execute_one_attempt(nxt)
        completed = sorted(j for j, s in self.state.items() if s == "COMPLETED")
        failed = sorted(j for j, s in self.state.items() if s == "FAILED")
        skipped = sorted(j for j, s in self.state.items() if s == "SKIPPED")
        return {
            "completed": completed,
            "failed": failed,
            "skipped": skipped,
            "history": self.history,
            "total_ticks": self.tick,
        }


def schedule_cron_jobs_legacy(jobs: list[dict], attempts_outcomes: dict[str, list[bool]], max_global_ticks: int) -> dict:
    cleaned = []
    seen = set()
    if isinstance(jobs, list):
        for item in jobs:
            if isinstance(item, dict) and "id" in item:
                jid = str(item.get("id", "")).strip()
                if jid and jid not in seen:
                    seen.add(jid)
                    cleaned.append(item)
    engine = _LegacyWorkflowEngine(cleaned, attempts_outcomes, max_global_ticks)
    return engine.run()

class _LegacyWorkflowEngine:
    def __init__(self, job_specs, outcomes, max_ticks):
        self.specs = {}
        self.outcomes = outcomes or {}
        self.max_ticks = max(0, int(max_ticks))
        self.state = {}
        self.attempts_used = {}
        self.deps_of = {}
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
        seen = set()
        for raw in job_specs or []:
            if not isinstance(raw, dict) or "id" not in raw:
                continue
            jid = str(raw.get("id", "")).strip()
            if not jid or jid in seen:
                continue
            seen.add(jid)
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
            self.specs[jid] = {"id": jid, "max_retries": mr, "priority": prio}
            self.deps_of[jid] = parsed_deps
            self.state[jid] = "PENDING"
            self.attempts_used[jid] = 0

    def _propagate_all_skips(self):
        changed = True
        while changed:
            changed = False
            for jid, deps in self.deps_of.items():
                if self.state[jid] not in ("PENDING", "RETRYING"):
                    continue
                for did, mode in deps:
                    if mode == "HARD" and self.state.get(did) in ("FAILED", "SKIPPED"):
                        self.state[jid] = "SKIPPED"
                        changed = True
                        break

    def _is_job_ready(self, jid):
        if self.state[jid] not in ("PENDING", "RETRYING"):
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
        candidates = [
            (-self.specs[jid]["priority"], jid)
            for jid in self.specs
            if self._is_job_ready(jid)
        ]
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
        else:
            self.history.append((self.tick, jid, "FAIL"))
            if self.attempts_used[jid] <= self.specs[jid]["max_retries"]:
                self.state[jid] = "RETRYING"
            else:
                self.state[jid] = "FAILED"
                self._propagate_all_skips()

    def run(self):
        while self.tick < self.max_ticks:
            self._propagate_all_skips()
            nxt = self._pick_next_ready()
            if nxt is None:
                break
            self._execute_one_attempt(nxt)
        self._propagate_all_skips()
        return {
            "completed": sorted(j for j, s in self.state.items() if s == "COMPLETED"),
            "failed": sorted(j for j, s in self.state.items() if s == "FAILED"),
            "skipped": sorted(j for j, s in self.state.items() if s == "SKIPPED"),
            "history": self.history,
            "total_ticks": self.tick,
        }


def schedule_cron_jobs_legacy(
    jobs: list[dict],
    attempts_outcomes: dict[str, list[bool]],
    max_global_ticks: int,
) -> dict:
    return _LegacyWorkflowEngine(jobs, attempts_outcomes, max_global_ticks).run()

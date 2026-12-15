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
        seen = set()
        for raw in job_specs:
            if not isinstance(raw, dict):
                continue
            job_id = str(raw.get("id", "")).strip()
            if not job_id or job_id in seen:
                continue
            seen.add(job_id)
            try:
                retries = max(0, int(raw.get("max_retries", 0)))
            except (TypeError, ValueError):
                retries = 0
            try:
                priority = int(raw.get("priority", 0))
            except (TypeError, ValueError):
                priority = 0
            dependencies = []
            for dependency in raw.get("deps", []) or []:
                if isinstance(dependency, str):
                    dependency_id, mode = dependency.strip(), "HARD"
                elif isinstance(dependency, dict):
                    dependency_id = str(dependency.get("id", "")).strip()
                    mode = str(dependency.get("mode", "HARD")).strip().upper()
                    if mode not in ("HARD", "SOFT"):
                        mode = "HARD"
                else:
                    continue
                if dependency_id:
                    dependencies.append((dependency_id, mode))
            self.specs[job_id] = {"max_retries": retries, "priority": priority}
            self.deps_of[job_id] = dependencies
            self.state[job_id] = "PENDING"
            self.attempts_used[job_id] = 0

    def _propagate_all_skips(self):
        changed = True
        while changed:
            changed = False
            for job_id, dependencies in self.deps_of.items():
                if self.state[job_id] not in ("PENDING", "RETRYING"):
                    continue
                for dependency_id, mode in dependencies:
                    if mode == "HARD" and self.state.get(dependency_id) in ("FAILED", "SKIPPED"):
                        self.state[job_id] = "SKIPPED"
                        changed = True
                        break

    def _is_job_ready(self, job_id):
        if self.state[job_id] not in ("PENDING", "RETRYING"):
            return False
        for dependency_id, mode in self.deps_of[job_id]:
            if dependency_id not in self.state:
                return False
            dependency_state = self.state[dependency_id]
            if mode == "HARD":
                if dependency_state != "COMPLETED":
                    return False
            elif dependency_state not in ("COMPLETED", "FAILED", "SKIPPED"):
                return False
        return True

    def _pick_next_ready(self):
        candidates = [
            (-self.specs[job_id]["priority"], job_id)
            for job_id in self.specs if self._is_job_ready(job_id)
        ]
        return min(candidates)[1] if candidates else None

    def _execute_one_attempt(self, job_id):
        attempt = self.attempts_used[job_id]
        self.attempts_used[job_id] += 1
        self.tick += 1
        outcomes = self.outcomes.get(job_id, [])
        success = bool(outcomes[attempt]) if attempt < len(outcomes) else False
        if success:
            self.state[job_id] = "COMPLETED"
            self.history.append((self.tick, job_id, "OK"))
            return
        self.history.append((self.tick, job_id, "FAIL"))
        if self.attempts_used[job_id] < 1 + self.specs[job_id]["max_retries"]:
            self.state[job_id] = "RETRYING"
        else:
            self.state[job_id] = "FAILED"
            self._propagate_all_skips()

    def run(self):
        while self.tick < self.max_ticks:
            self._propagate_all_skips()
            next_job = self._pick_next_ready()
            if next_job is None:
                break
            self._execute_one_attempt(next_job)
        return {
            "completed": sorted(job for job, state in self.state.items() if state == "COMPLETED"),
            "failed": sorted(job for job, state in self.state.items() if state == "FAILED"),
            "skipped": sorted(job for job, state in self.state.items() if state == "SKIPPED"),
            "history": self.history,
            "total_ticks": self.tick,
        }


def schedule_cron_jobs_legacy(jobs: list[dict], attempts_outcomes: dict[str, list[bool]], max_global_ticks: int) -> dict:
    return _LegacyWorkflowEngine(jobs if isinstance(jobs, list) else [], attempts_outcomes, max_global_ticks).run()

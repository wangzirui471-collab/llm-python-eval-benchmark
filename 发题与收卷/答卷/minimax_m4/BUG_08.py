class _LegacyWorkflowEngine:
    def __init__(self, job_specs, outcomes, max_ticks):
        self.specs = {}
        self.outcomes = outcomes or {}
        try:
            self.max_ticks = max(0, int(max_ticks))
        except (TypeError, ValueError):
            self.max_ticks = 0
        self.state = {}
        self.attempts_used = {}
        self.deps_of = {}
        self.rev_deps = {}
        self.history = []
        self.tick = 0
        self._load_specs(job_specs)

    @staticmethod
    def _parse_dep(raw_dep):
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
        for raw in job_specs or []:
            if not isinstance(raw, dict):
                continue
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
        """级联跳过：仅沿 HARD 依赖边传播，且仅当上游已进入 FAILED / SKIPPED 终态时触发。

        缺陷修复 1：SOFT 依赖绝不参与级联——软依赖失败/被跳过时下游仍须正常排队运行。
        缺陷修复 2：只在本任务重试次数耗尽、正式进入终态后才调用，绝不在尚可重试时
        提前把下游硬依赖任务标为 SKIPPED。
        """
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
        outcomes_list = self.outcomes.get(jid, []) or []
        ok = bool(outcomes_list[idx]) if idx < len(outcomes_list) else False
        if ok:
            self.state[jid] = "COMPLETED"
            self.history.append((self.tick, jid, "OK"))
            return
        self.history.append((self.tick, jid, "FAIL"))
        if self.attempts_used[jid] < 1 + self.specs[jid]["max_retries"]:
            # 仍可重试：保持非终态 RETRYING，绝不触发下游级联跳过
            self.state[jid] = "RETRYING"
            return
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


def _normalize_legacy_jobs(jobs):
    if not isinstance(jobs, list):
        return []
    cleaned = []
    seen = set()
    for item in jobs:
        if not isinstance(item, dict) or "id" not in item:
            continue
        jid = str(item.get("id", "")).strip()
        if jid and jid not in seen:
            seen.add(jid)
            cleaned.append(item)
    return cleaned


def schedule_cron_jobs_legacy(jobs: list, attempts_outcomes: dict, max_global_ticks: int) -> dict:
    normalized = _normalize_legacy_jobs(jobs)
    engine = _LegacyWorkflowEngine(normalized, attempts_outcomes, max_global_ticks)
    return engine.run()

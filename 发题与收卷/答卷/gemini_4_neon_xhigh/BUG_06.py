def _clean_path_token(raw_path) -> str:
    if not raw_path:
        return "/"
    parts = [seg for seg in str(raw_path).split("/") if seg]
    return "/" if not parts else "/" + "/".join(parts)


def _split_action_tokens(raw_actions) -> list[str]:
    out = []
    if not isinstance(raw_actions, (list, tuple)):
        return out
    for item in raw_actions:
        s = str(item).strip().upper()
        if s and s not in out:
            out.append(s)
    return out


class _PolicyCompileContext:
    def __init__(self, role_defs, binding_rows):
        self.role_map = {}
        self.binding_index = {}
        self.inherit_cache = {}
        self._ingest_roles(role_defs)
        self._ingest_bindings(binding_rows)

    def _ingest_roles(self, role_defs):
        for r in role_defs:
            rname = str(r.get("name", "")).strip()
            if not rname:
                continue
            parents = []
            for p in r.get("parents", []) or []:
                pname = str(p).strip()
                if pname and pname not in parents:
                    parents.append(pname)
            norm_rules = []
            for rule in r.get("rules", []) or []:
                eff = str(rule.get("effect", "DENY")).strip().upper()
                if eff not in ("ALLOW", "DENY"):
                    eff = "DENY"
                rpath = _clean_path_token(rule.get("path", "/"))
                is_wildcard = False
                base_prefix = rpath
                if rpath == "/*":
                    is_wildcard = True
                    base_prefix = "/"
                elif rpath.endswith("/*"):
                    is_wildcard = True
                    base_prefix = rpath[:-2] or "/"
                try:
                    prio = int(rule.get("priority", 0))
                except (TypeError, ValueError):
                    prio = 0
                norm_rules.append({
                    "effect": eff,
                    "raw_path": rpath,
                    "prefix": base_prefix,
                    "wildcard": is_wildcard,
                    "priority": prio,
                    "actions": _split_action_tokens(rule.get("actions", [])),
                    "role": rname,
                })
            self.role_map[rname] = {"name": rname, "parents": parents, "rules": norm_rules}

    def _ingest_bindings(self, binding_rows):
        for b in binding_rows:
            principal = str(b.get("principal", "")).strip()
            tenant = str(b.get("tenant", "")).strip()
            role = str(b.get("role", "")).strip()
            if not principal or not tenant or not role:
                continue
            try:
                exp = int(b.get("expires_at", 0))
            except (TypeError, ValueError):
                exp = 0
            self.binding_index.setdefault((principal, tenant), []).append((role, exp))

    def expand_role_tree(self, root_role):
        if root_role in self.inherit_cache:
            return self.inherit_cache[root_role]
        visited = set()
        ordered = []
        stack = [root_role]
        while stack:
            cur = stack.pop()
            if cur in visited or cur not in self.role_map:
                continue
            visited.add(cur)
            ordered.append(cur)
            for p in reversed(self.role_map[cur]["parents"]):
                if p not in visited:
                    stack.append(p)
        self.inherit_cache[root_role] = ordered
        return ordered

    def collect_effective_rules(self, principal, tenant, now_ts):
        seen_roles = []
        seen_set = set()
        for role_name, exp in self.binding_index.get((principal, tenant), []):
            if now_ts < exp:
                for rname in self.expand_role_tree(role_name):
                    if rname not in seen_set:
                        seen_set.add(rname)
                        seen_roles.append(rname)
        rules = []
        for rname in seen_roles:
            spec = self.role_map.get(rname)
            if spec:
                rules.extend(spec["rules"])
        return rules

    def match_single_rule(self, rule, req_path, req_act):
        actions = rule["actions"]
        if "*" not in actions and req_act not in actions:
            return False
        if not rule["wildcard"]:
            return req_path == rule["raw_path"]
        prefix = rule["prefix"]
        if prefix == "/":
            return True
        return req_path == prefix or req_path.startswith(prefix + "/")

    def evaluate_query(self, query):
        principal = str(query.get("principal", "")).strip()
        tenant = str(query.get("tenant", "")).strip()
        req_path = _clean_path_token(query.get("path", "/"))
        req_act = str(query.get("action", "")).strip().upper()
        try:
            now_ts = int(query.get("now", 0))
        except (TypeError, ValueError):
            now_ts = 0
        matched = [
            rule
            for rule in self.collect_effective_rules(principal, tenant, now_ts)
            if self.match_single_rule(rule, req_path, req_act)
        ]
        if not matched:
            return {"allowed": False, "reason": "NO_MATCH", "effective_priority": None, "matched_roles": []}
        max_prio = max(r["priority"] for r in matched)
        top_group = [r for r in matched if r["priority"] == max_prio]
        if any(r["effect"] == "DENY" for r in top_group):
            return {
                "allowed": False,
                "reason": "EXPLICIT_DENY",
                "effective_priority": max_prio,
                "matched_roles": sorted({r["role"] for r in top_group if r["effect"] == "DENY"}),
            }
        return {
            "allowed": True,
            "reason": "ALLOWED",
            "effective_priority": max_prio,
            "matched_roles": sorted({r["role"] for r in top_group}),
        }


def compile_access_policy(roles: list[dict], bindings: list[dict], queries: list[dict]) -> list[dict]:
    ctx = _PolicyCompileContext(roles, bindings)
    return [ctx.evaluate_query(q) for q in queries]

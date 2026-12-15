def _clean_path_token(raw_path):
    if not raw_path:
        return "/"
    parts = []
    for seg in str(raw_path).split("/"):
        if seg:
            parts.append(seg)
    if not parts:
        return "/"
    return "/" + "/".join(parts)


def _split_action_tokens(raw_actions):
    out = []
    if not isinstance(raw_actions, (list, tuple, set)):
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
        self._effective_cache = {}
        self.audit_hits = 0
        self._ingest_roles(role_defs)
        self._ingest_bindings(binding_rows)

    def _ingest_roles(self, role_defs):
        for r in role_defs or []:
            if not isinstance(r, dict):
                continue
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
                if not isinstance(rule, dict):
                    continue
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
                prio_raw = rule.get("priority", 0)
                try:
                    prio = int(prio_raw)
                except (TypeError, ValueError):
                    prio = 0
                acts = _split_action_tokens(rule.get("actions", []))
                if not acts:
                    continue
                norm_rules.append({
                    "effect": eff,
                    "raw_path": rpath,
                    "prefix": base_prefix,
                    "wildcard": is_wildcard,
                    "priority": prio,
                    "actions": acts,
                    "role": rname,
                })
            self.role_map[rname] = {
                "name": rname,
                "parents": parents,
                "rules": norm_rules,
            }

    def _ingest_bindings(self, binding_rows):
        for b in binding_rows or []:
            if not isinstance(b, dict):
                continue
            principal = str(b.get("principal", "")).strip()
            tenant = str(b.get("tenant", "")).strip()
            role = str(b.get("role", "")).strip()
            if not principal or not tenant or not role:
                continue
            try:
                exp = int(b.get("expires_at", 0))
            except (TypeError, ValueError):
                exp = 0
            key = (principal, tenant)
            if key not in self.binding_index:
                self.binding_index[key] = []
            self.binding_index[key].append((role, exp))

    def expand_role_tree(self, root_role):
        if root_role in self.inherit_cache:
            return self.inherit_cache[root_role]
        visited = set()
        ordered = []
        stack = [root_role]
        while stack:
            cur = stack.pop()
            if cur in visited:
                continue
            visited.add(cur)
            if cur not in self.role_map:
                continue
            ordered.append(cur)
            for p in reversed(self.role_map[cur]["parents"]):
                if p not in visited:
                    stack.append(p)
        self.inherit_cache[root_role] = ordered
        return ordered

    def _build_effective_bundle(self, active_roots):
        """按生效绑定展开角色继承并汇总全部规则，同时建立动作倒排索引。

        缺陷修复：原实现用 (path, action, priority) 作槽位去重，导致同路径同动作同优先级的
        DENY 规则会被后遍历到的 ALLOW 覆盖（反之亦然），破坏“最高优先级内显式拒绝优先”。
        这里必须保留全部规则，逐条参与判决。
        性能修复：按生效绑定集合缓存汇总结果，并建立 action 倒排索引，避免每条查询重建全表。
        """
        seen_roles = []
        seen_set = set()
        for root in active_roots:
            for rname in self.expand_role_tree(root):
                if rname not in seen_set:
                    seen_set.add(rname)
                    seen_roles.append(rname)
        merged = []
        by_action = {}
        by_path = {}
        by_prefix = {}
        global_rules = []
        for rname in seen_roles:
            spec = self.role_map.get(rname)
            if not spec:
                continue
            for rule in spec["rules"]:
                merged.append(rule)
                for act in rule["actions"]:
                    by_action.setdefault(act, []).append(rule)
                if not rule["wildcard"]:
                    by_path.setdefault(rule["raw_path"], []).append(rule)
                elif rule["prefix"] == "/":
                    global_rules.append(rule)
                else:
                    by_prefix.setdefault(rule["prefix"], []).append(rule)
        return {
            "rules": merged,
            "by_action": by_action,
            "by_path": by_path,
            "by_prefix": by_prefix,
            "global": global_rules,
        }

    def collect_effective_rules(self, principal, tenant, now_ts):
        active_roots = []
        for role_name, exp in self.binding_index.get((principal, tenant), []):
            if now_ts < exp:
                active_roots.append(role_name)
        if not active_roots:
            return {"rules": [], "by_action": {}, "by_path": {},
                    "by_prefix": {}, "global": []}
        key = (principal, tenant, tuple(sorted(set(active_roots))))
        bundle = self._effective_cache.get(key)
        if bundle is None:
            bundle = self._build_effective_bundle(active_roots)
            self._effective_cache[key] = bundle
        return bundle

    @staticmethod
    def match_single_rule(rule, req_path, req_act):
        actions = rule["actions"]
        if "*" not in actions and req_act not in actions:
            return False
        if not rule["wildcard"]:
            return req_path == rule["raw_path"]
        prefix = rule["prefix"]
        if prefix == "/":
            return True
        # 缺陷修复：通配前缀必须严格在 "/" 边界匹配，
        # 禁止用 startswith(prefix) 让 /api/admin/* 误命中 /api/administrator。
        if req_path == prefix:
            return True
        return req_path.startswith(prefix + "/")

    def evaluate_query(self, query):
        principal = str(query.get("principal", "")).strip()
        tenant = str(query.get("tenant", "")).strip()
        req_path = _clean_path_token(query.get("path", "/"))
        req_act = str(query.get("action", "")).strip().upper()
        try:
            now_ts = int(query.get("now", 0))
        except (TypeError, ValueError):
            now_ts = 0
        bundle = self.collect_effective_rules(principal, tenant, now_ts)
        # 动作倒排索引：只需检查动作命中的规则（含 "*" 通配规则的 by_action["*"]）
        action_cands = list(bundle["by_action"].get(req_act, ()))
        action_ids = {id(r) for r in action_cands}
        for rule in bundle["by_action"].get("*", ()):
            if id(rule) not in action_ids:
                action_ids.add(id(rule))
                action_cands.append(rule)

        # 路径倒排索引：精确路径 + 逐级前缀 + 全局通配，避免遍历全部规则
        path_cands = list(bundle["by_path"].get(req_path, ()))
        # 通配前缀规则 /a/b/* 既匹配 /a/b/... 也匹配 /a/b 本身
        path_cands.extend(bundle["by_prefix"].get(req_path, ()))
        if req_path != "/":
            prefix = req_path
            while True:
                pos = prefix.rfind("/")
                if pos <= 0:
                    break
                prefix = prefix[:pos]
                path_cands.extend(bundle["by_prefix"].get(prefix, ()))
        path_cands.extend(bundle["global"])

        if len(action_cands) <= len(path_cands):
            small, other_ids = action_cands, {id(r) for r in path_cands}
        else:
            small, other_ids = path_cands, action_ids
        matched = []
        for rule in small:
            if id(rule) in other_ids and self.match_single_rule(rule, req_path, req_act):
                matched.append(rule)
                self.audit_hits += 1
        if not matched:
            return {
                "allowed": False,
                "reason": "NO_MATCH",
                "effective_priority": None,
                "matched_roles": [],
            }
        max_prio = max(r["priority"] for r in matched)
        top_group = [r for r in matched if r["priority"] == max_prio]
        deny_rules = [r for r in top_group if r["effect"] == "DENY"]
        if deny_rules:
            deny_roles = sorted({r["role"] for r in deny_rules})
            return {
                "allowed": False,
                "reason": "EXPLICIT_DENY",
                "effective_priority": max_prio,
                "matched_roles": deny_roles,
            }
        allow_roles = sorted({r["role"] for r in top_group})
        return {
            "allowed": True,
            "reason": "ALLOWED",
            "effective_priority": max_prio,
            "matched_roles": allow_roles,
        }


def compile_access_policy(roles: list, bindings: list, queries: list) -> list:
    ctx = _PolicyCompileContext(roles, bindings)
    results = []
    for q in queries or []:
        results.append(ctx.evaluate_query(q if isinstance(q, dict) else {}))
    return results

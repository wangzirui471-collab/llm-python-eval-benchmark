def _clean_path_token(raw_path):
    if not raw_path:
        return "/"
    parts = [segment for segment in str(raw_path).split("/") if segment]
    return "/" + "/".join(parts) if parts else "/"


def _split_action_tokens(raw_actions):
    if not isinstance(raw_actions, (list, tuple)):
        return []
    result = []
    for item in raw_actions:
        action = str(item).strip().upper()
        if action and action not in result:
            result.append(action)
    return result


class _PolicyCompileContext:
    def __init__(self, role_defs, binding_rows):
        self.role_map = {}
        self.binding_index = {}
        self.inherit_cache = {}
        for role in role_defs:
            name = str(role.get("name", "")).strip()
            if not name:
                continue
            parents = []
            for parent in role.get("parents", []) or []:
                parent_name = str(parent).strip()
                if parent_name and parent_name not in parents:
                    parents.append(parent_name)
            rules = []
            for raw_rule in role.get("rules", []) or []:
                effect = str(raw_rule.get("effect", "DENY")).strip().upper()
                if effect not in ("ALLOW", "DENY"):
                    effect = "DENY"
                path = _clean_path_token(raw_rule.get("path", "/"))
                wildcard = path == "/*" or path.endswith("/*")
                prefix = "/" if path == "/*" else (path[:-2] or "/" if wildcard else path)
                try:
                    priority = int(raw_rule.get("priority", 0))
                except (TypeError, ValueError):
                    priority = 0
                rules.append({
                    "effect": effect,
                    "path": path,
                    "wildcard": wildcard,
                    "prefix": prefix,
                    "priority": priority,
                    "actions": _split_action_tokens(raw_rule.get("actions", [])),
                    "role": name,
                })
            self.role_map[name] = {"parents": parents, "rules": rules}
        for binding in binding_rows:
            principal = str(binding.get("principal", "")).strip()
            tenant = str(binding.get("tenant", "")).strip()
            role = str(binding.get("role", "")).strip()
            if not principal or not tenant or not role:
                continue
            try:
                expires = int(binding.get("expires_at", 0))
            except (TypeError, ValueError):
                expires = 0
            self.binding_index.setdefault((principal, tenant), []).append((role, expires))

    def expand_role_tree(self, root_role):
        if root_role in self.inherit_cache:
            return self.inherit_cache[root_role]
        visited = set()
        ordered = []
        stack = [root_role]
        while stack:
            current = stack.pop()
            if current in visited:
                continue
            visited.add(current)
            if current not in self.role_map:
                continue
            ordered.append(current)
            for parent in reversed(self.role_map[current]["parents"]):
                if parent not in visited:
                    stack.append(parent)
        self.inherit_cache[root_role] = ordered
        return ordered

    def collect_effective_rules(self, principal, tenant, now):
        active_roots = [role for role, expires in self.binding_index.get((principal, tenant), []) if now < expires]
        seen = set()
        rules = []
        for root in active_roots:
            for role_name in self.expand_role_tree(root):
                if role_name in seen:
                    continue
                seen.add(role_name)
                rules.extend(self.role_map[role_name]["rules"])
        return rules

    def match_single_rule(self, rule, request_path, request_action):
        if "*" not in rule["actions"] and request_action not in rule["actions"]:
            return False
        if not rule["wildcard"]:
            return request_path == rule["path"]
        prefix = rule["prefix"]
        if prefix == "/":
            return True
        return request_path == prefix or request_path.startswith(prefix + "/")

    def evaluate_query(self, query):
        principal = str(query.get("principal", "")).strip()
        tenant = str(query.get("tenant", "")).strip()
        path = _clean_path_token(query.get("path", "/"))
        action = str(query.get("action", "")).strip().upper()
        try:
            now = int(query.get("now", 0))
        except (TypeError, ValueError):
            now = 0
        matched = [
            rule for rule in self.collect_effective_rules(principal, tenant, now)
            if self.match_single_rule(rule, path, action)
        ]
        if not matched:
            return {"allowed": False, "reason": "NO_MATCH", "effective_priority": None, "matched_roles": []}
        priority = max(rule["priority"] for rule in matched)
        top = [rule for rule in matched if rule["priority"] == priority]
        denied = any(rule["effect"] == "DENY" for rule in top)
        return {
            "allowed": not denied,
            "reason": "EXPLICIT_DENY" if denied else "ALLOWED",
            "effective_priority": priority,
            "matched_roles": sorted({rule["role"] for rule in top}),
        }


def compile_access_policy(roles: list[dict], bindings: list[dict], queries: list[dict]) -> list[dict]:
    context = _PolicyCompileContext(roles, bindings)
    return [context.evaluate_query(query) for query in queries]

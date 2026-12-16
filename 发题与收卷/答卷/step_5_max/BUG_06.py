from collections import deque
from copy import deepcopy
from decimal import Decimal, ROUND_HALF_UP, localcontext
import hashlib
import heapq


def compile_access_policy(roles: list[dict], bindings: list[dict], queries: list[dict]) -> list[dict]:
    def clean_path(path):
        if not path:
            return "/"
        parts = [part for part in str(path).split("/") if part]
        return "/" + "/".join(parts) if parts else "/"

    role_map = {}
    for role in roles:
        name = str(role.get("name", "")).strip()
        if not name:
            continue
        rules = []
        for raw_rule in role.get("rules", []) or []:
            path = clean_path(raw_rule.get("path", "/"))
            wildcard = path == "/*" or path.endswith("/*")
            prefix = "/" if path == "/*" else (path[:-2] or "/" if wildcard else path)
            try:
                priority = int(raw_rule.get("priority", 0))
            except (TypeError, ValueError):
                priority = 0
            actions = {str(action).strip().upper() for action in raw_rule.get("actions", []) or []
                       if str(action).strip()}
            effect = str(raw_rule.get("effect", "DENY")).strip().upper()
            if effect not in ("ALLOW", "DENY"):
                effect = "DENY"
            rules.append({"effect": effect, "path": path, "prefix": prefix,
                          "wildcard": wildcard, "priority": priority,
                          "actions": actions, "role": name})
        role_map[name] = {"parents": [str(p).strip() for p in role.get("parents", []) or []
                                      if str(p).strip()], "rules": rules}
    binding_index = {}
    for binding in bindings:
        principal = str(binding.get("principal", "")).strip()
        tenant = str(binding.get("tenant", "")).strip()
        role = str(binding.get("role", "")).strip()
        if not principal or not tenant or not role:
            continue
        try:
            expires = int(binding.get("expires_at", 0))
        except (TypeError, ValueError):
            expires = 0
        binding_index.setdefault((principal, tenant), []).append((role, expires))
    expansion_cache = {}

    def expand(root):
        if root in expansion_cache:
            return expansion_cache[root]
        seen = set()
        result = []
        stack = [root]
        while stack:
            current = stack.pop()
            if current in seen or current not in role_map:
                continue
            seen.add(current)
            result.append(current)
            stack.extend(reversed(role_map[current]["parents"]))
        expansion_cache[root] = result
        return result

    def matches(rule, path, action):
        if "*" not in rule["actions"] and action not in rule["actions"]:
            return False
        if not rule["wildcard"]:
            return path == rule["path"]
        prefix = rule["prefix"]
        return prefix == "/" or path == prefix or path.startswith(prefix + "/")

    results = []
    for query in queries:
        principal = str(query.get("principal", "")).strip()
        tenant = str(query.get("tenant", "")).strip()
        path = clean_path(query.get("path", "/"))
        action = str(query.get("action", "")).strip().upper()
        try:
            now = int(query.get("now", 0))
        except (TypeError, ValueError):
            now = 0
        active_roles = set()
        for role, expires in binding_index.get((principal, tenant), []):
            if now < expires:
                active_roles.update(expand(role))
        matched = [rule for role in active_roles for rule in role_map[role]["rules"]
                   if matches(rule, path, action)]
        if not matched:
            results.append({"allowed": False, "reason": "NO_MATCH",
                            "effective_priority": None, "matched_roles": []})
            continue
        priority = max(rule["priority"] for rule in matched)
        top = [rule for rule in matched if rule["priority"] == priority]
        denied = [rule for rule in top if rule["effect"] == "DENY"]
        results.append({"allowed": not denied,
                        "reason": "EXPLICIT_DENY" if denied else "ALLOWED",
                        "effective_priority": priority,
                        "matched_roles": sorted({rule["role"] for rule in (denied or top)})})
    return results

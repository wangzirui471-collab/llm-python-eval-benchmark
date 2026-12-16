from collections import deque
from copy import deepcopy
from decimal import Decimal, ROUND_HALF_UP, localcontext
import hashlib
import heapq


def evaluate_feature_flags(flags_spec: dict[str, dict], requests: list[dict]) -> list[dict]:
    def bucket(flag_name, user_id):
        digest = hashlib.sha256(f"{flag_name}:{user_id}".encode("utf-8")).digest()
        return int.from_bytes(digest[:4], "big") % 10000

    def condition_matches(condition, attrs):
        if len(condition) != 3:
            return False
        field, operator, target = condition
        if field not in attrs:
            return False
        left = attrs[field]
        try:
            if operator == "eq":
                return left == target
            if operator == "neq":
                return left != target
            if operator == "in":
                return target is not None and left in target
            if operator == "gte":
                return left is not None and target is not None and left >= target
            if operator == "lte":
                return left is not None and target is not None and left <= target
            if operator == "contains":
                return left is not None and target is not None and target in left
        except TypeError:
            return False
        return False

    results = []
    for raw_request in requests:
        request = {
            "user_id": str(raw_request.get("user_id", "")),
            "env": str(raw_request.get("env", "prod")),
            "attrs": {str(k): v for k, v in (raw_request.get("attrs") or {}).items()},
            "req_overrides": {str(k): v for k, v in (raw_request.get("req_overrides") or {}).items()},
        }
        values = {}
        sources = {}
        for flag_name, spec in flags_spec.items():
            overrides = request["req_overrides"]
            if flag_name in overrides and overrides[flag_name] is not None:
                values[flag_name], sources[flag_name] = overrides[flag_name], "req_override"
                continue
            user_overrides = spec.get("user_overrides") or {}
            if request["user_id"] in user_overrides and user_overrides[request["user_id"]] is not None:
                values[flag_name] = user_overrides[request["user_id"]]
                sources[flag_name] = "user_override"
                continue
            matched = False
            for rule in spec.get("rollout", []) or []:
                if rule.get("env") is not None and rule["env"] != request["env"]:
                    continue
                if not all(condition_matches(condition, request["attrs"])
                           for condition in (rule.get("conditions") or [])):
                    continue
                percent = int(rule.get("percent", 10000))
                if percent < 10000 and bucket(flag_name, request["user_id"]) >= percent:
                    continue
                values[flag_name] = rule.get("value")
                sources[flag_name] = "rule"
                matched = True
                break
            if not matched:
                values[flag_name] = spec.get("default")
                sources[flag_name] = "default"
        results.append({"user_id": request["user_id"], "env": request["env"],
                        "values": values, "sources": sources})
    return results

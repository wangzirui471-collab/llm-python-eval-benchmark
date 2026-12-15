import hashlib


class _RuleMatcher:
    def match_all(self, conditions, attrs):
        for condition in conditions:
            if len(condition) != 3:
                return False
            field, operator, target = condition
            if field not in attrs:
                return False
            left = attrs[field]
            try:
                if operator == "eq":
                    result = left == target
                elif operator == "neq":
                    result = left != target
                elif operator == "in":
                    result = target is not None and left in target
                elif operator == "gte":
                    result = left is not None and target is not None and left >= target
                elif operator == "lte":
                    result = left is not None and target is not None and left <= target
                elif operator == "contains":
                    result = left is not None and target is not None and target in left
                else:
                    return False
            except TypeError:
                return False
            if not result:
                return False
        return True


def _bucket_score(flag_name, user_id):
    digest = hashlib.sha256(f"{flag_name}:{user_id}".encode("utf-8")).digest()
    return int.from_bytes(digest[:4], "big") % 10000


def _resolve_single_flag(flag_name, spec, request, matcher):
    user_id = request["user_id"]
    request_overrides = request["req_overrides"]
    if flag_name in request_overrides:
        return request_overrides[flag_name], "req_override"
    user_overrides = spec.get("user_overrides") or {}
    if user_id in user_overrides:
        return user_overrides[user_id], "user_override"
    for rule in spec.get("rollout", []):
        rule_env = rule.get("env")
        if rule_env is not None and rule_env != request["env"]:
            continue
        if not matcher.match_all(rule.get("conditions") or [], request["attrs"]):
            continue
        percent = int(rule.get("percent", 10000))
        if percent < 10000 and _bucket_score(flag_name, user_id) >= percent:
            continue
        return rule.get("value"), "rule"
    return spec.get("default"), "default"


class _FlagEvaluator:
    def __init__(self, flags_spec):
        self.flags_spec = flags_spec
        self.matcher = _RuleMatcher()

    def eval_one(self, raw_request):
        request = {
            "user_id": str(raw_request.get("user_id", "")),
            "env": str(raw_request.get("env", "prod")),
            "attrs": {str(k): v for k, v in (raw_request.get("attrs") or {}).items()},
            "req_overrides": {str(k): v for k, v in (raw_request.get("req_overrides") or {}).items()},
        }
        values = {}
        sources = {}
        for flag_name, spec in self.flags_spec.items():
            value, source = _resolve_single_flag(flag_name, spec, request, self.matcher)
            values[flag_name] = value
            sources[flag_name] = source
        return {
            "user_id": request["user_id"],
            "env": request["env"],
            "values": values,
            "sources": sources,
        }

    def eval_batch(self, requests):
        return [self.eval_one(request) for request in requests]


def evaluate_feature_flags(flags_spec: dict[str, dict], requests: list[dict]) -> list[dict]:
    return _FlagEvaluator(flags_spec).eval_batch(requests)

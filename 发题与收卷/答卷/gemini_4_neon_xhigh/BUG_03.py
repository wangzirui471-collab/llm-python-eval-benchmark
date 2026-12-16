import hashlib


class _RuleMatcher:
    def __init__(self):
        self._compiled_ops = {
            "eq": lambda l, r: l == r,
            "neq": lambda l, r: l != r,
            "in": lambda l, r: r is not None and l in r,
            "gte": self._op_gte,
            "lte": self._op_lte,
            "contains": self._op_contains,
        }

    @staticmethod
    def _op_gte(left, right) -> bool:
        if left is None or right is None:
            return False
        try:
            return left >= right
        except TypeError:
            return False

    @staticmethod
    def _op_lte(left, right) -> bool:
        if left is None or right is None:
            return False
        try:
            return left <= right
        except TypeError:
            return False

    @staticmethod
    def _op_contains(left, right) -> bool:
        if left is None or right is None:
            return False
        try:
            return right in left
        except TypeError:
            return False

    def match_all(self, conditions: list[tuple], attrs: dict) -> bool:
        for cond in conditions:
            if len(cond) != 3:
                return False
            field, op, target = cond
            fn = self._compiled_ops.get(op)
            if fn is None or field not in attrs or not fn(attrs[field], target):
                return False
        return True


def _bucket_score(flag_name: str, user_id: str) -> int:
    digest = hashlib.sha256(f"{flag_name}:{user_id}".encode("utf-8")).digest()
    return int.from_bytes(digest[:4], "big") % 10000


def _resolve_single_flag(
    flag_name: str,
    spec: dict,
    req: dict,
    matcher: _RuleMatcher,
) -> tuple[object, str]:
    user_id = req.get("user_id", "")
    env = req.get("env", "prod")
    attrs = req.get("attrs", {})
    req_ov = req.get("req_overrides") or {}
    user_ov = spec.get("user_overrides") or {}

    if flag_name in req_ov and req_ov[flag_name] is not None:
        return req_ov[flag_name], "req_override"

    if user_id in user_ov and user_ov[user_id] is not None:
        return user_ov[user_id], "user_override"

    for rule in spec.get("rollout", []):
        rule_env = rule.get("env")
        if rule_env is not None and rule_env != env:
            continue
        conds = rule.get("conditions") or []
        if not matcher.match_all(conds, attrs):
            continue
        pct = int(rule.get("percent", 10000))
        if pct < 10000 and _bucket_score(flag_name, user_id) >= pct:
            continue
        return rule.get("value"), "rule"

    return spec.get("default"), "default"


def evaluate_feature_flags(
    flags_spec: dict[str, dict],
    requests: list[dict],
) -> list[dict]:
    matcher = _RuleMatcher()
    indexed: dict[str, dict] = {}
    for name, spec in flags_spec.items():
        rules = [
            {
                "env": r.get("env"),
                "conditions": list(r.get("conditions") or []),
                "percent": int(r.get("percent", 10000)),
                "value": r.get("value"),
            }
            for r in spec.get("rollout", [])
        ]
        indexed[name] = {
            "default": spec.get("default"),
            "user_overrides": dict(spec.get("user_overrides") or {}),
            "rollout": rules,
        }

    out = []
    for raw_req in requests:
        req = {
            "user_id": str(raw_req.get("user_id", "")),
            "env": str(raw_req.get("env", "prod")),
            "attrs": {str(k): v for k, v in (raw_req.get("attrs") or {}).items()},
            "req_overrides": {str(k): v for k, v in (raw_req.get("req_overrides") or {}).items()},
        }
        values = {}
        sources = {}
        for flag_name, spec in indexed.items():
            val, src = _resolve_single_flag(flag_name, spec, req, matcher)
            values[flag_name] = val
            sources[flag_name] = src
        out.append({
            "user_id": req["user_id"],
            "env": req["env"],
            "values": values,
            "sources": sources,
        })
    return out

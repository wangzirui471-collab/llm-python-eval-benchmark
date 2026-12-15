import hashlib


class _RuleMatcher:
    def __init__(self):
        self._compiled_ops = {
            "eq": self._op_eq,
            "neq": self._op_neq,
            "in": self._op_in,
            "gte": self._op_gte,
            "lte": self._op_lte,
            "contains": self._op_contains,
        }

    @staticmethod
    def _op_eq(left, right) -> bool:
        return left == right

    @staticmethod
    def _op_neq(left, right) -> bool:
        return left != right

    @staticmethod
    def _op_in(left, right) -> bool:
        if right is None:
            return False
        try:
            return left in right
        except TypeError:
            return False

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

    def match_all(self, conditions: list, attrs: dict) -> bool:
        for cond in conditions:
            if len(cond) != 3:
                return False
            field, op, target = cond
            fn = self._compiled_ops.get(op)
            if fn is None:
                return False
            if field not in attrs:
                return False
            if not fn(attrs[field], target):
                return False
        return True


def _bucket_score(flag_name: str, user_id: str) -> int:
    digest = hashlib.sha256(f"{flag_name}:{user_id}".encode("utf-8")).digest()
    raw = int.from_bytes(digest[:4], "big")
    return raw % 10000


def _resolve_single_flag(flag_name: str, spec: dict, req: dict, matcher: _RuleMatcher):
    """Resolve one flag for one request with strict falsey handling.

    No cross-request state: everything is derived from this request's data only.
    Precedence: req_override > user_override > rule > default.
    A key is "configured" when it is explicitly present and its value is not None.
    False / 0 / "" are valid configured values and must not be swallowed.
    """
    user_id = req["user_id"]
    env = req["env"]
    attrs = req["attrs"]
    req_ov = req["req_overrides"]

    # 1. request-level override (highest)
    if flag_name in req_ov and req_ov[flag_name] is not None:
        return req_ov[flag_name], "req_override"

    # 2. user-level override
    user_ov = spec["user_overrides"]
    if user_id in user_ov and user_ov[user_id] is not None:
        return user_ov[user_id], "user_override"

    # 3. rollout rules (first match wins); use an explicit hit flag so that
    #    a matched rule with a falsey value still counts as "rule".
    for rule in spec["rollout"]:
        rule_env = rule["env"]
        if rule_env is not None and rule_env != env:
            continue
        if not matcher.match_all(rule["conditions"], attrs):
            continue
        pct = rule["percent"]
        if pct < 10000 and _bucket_score(flag_name, user_id) >= pct:
            continue
        return rule["value"], "rule"

    # 4. default fallback
    return spec["default"], "default"


class _FlagEvaluator:
    def __init__(self, flags_spec: dict[str, dict]):
        self.flags_spec = flags_spec
        self.matcher = _RuleMatcher()

    def _compile_flag_index(self) -> dict[str, dict]:
        indexed: dict[str, dict] = {}
        for name, spec in self.flags_spec.items():
            rules = []
            for r in spec.get("rollout", []):
                rules.append({
                    "env": r.get("env"),
                    "conditions": list(r.get("conditions") or []),
                    "percent": int(r.get("percent", 10000)),
                    "value": r.get("value"),
                })
            indexed[name] = {
                "default": spec.get("default"),
                "user_overrides": dict(spec.get("user_overrides") or {}),
                "rollout": rules,
            }
        return indexed

    def _sanitize_request(self, req: dict) -> dict:
        raw_attrs = req.get("attrs") or {}
        clean_attrs = {}
        for k, v in raw_attrs.items():
            clean_attrs[str(k)] = v
        raw_ov = req.get("req_overrides") or {}
        clean_ov = {}
        for k, v in raw_ov.items():
            clean_ov[str(k)] = v
        return {
            "user_id": str(req.get("user_id", "")),
            "env": str(req.get("env", "prod")),
            "attrs": clean_attrs,
            "req_overrides": clean_ov,
        }

    def eval_one(self, raw_req: dict) -> dict:
        req = self._sanitize_request(raw_req)
        values = {}
        sources = {}
        for flag_name, spec in self._compiled_index.items():
            val, src = _resolve_single_flag(flag_name, spec, req, self.matcher)
            values[flag_name] = val
            sources[flag_name] = src
        return {
            "user_id": req["user_id"],
            "env": req["env"],
            "values": values,
            "sources": sources,
        }

    def eval_batch(self, requests: list[dict]) -> list[dict]:
        out = []
        source_hits: dict[str, int] = {}
        for raw_req in requests:
            res = self.eval_one(raw_req)
            for src in res["sources"].values():
                source_hits[src] = source_hits.get(src, 0) + 1
            out.append(res)
        self._last_summary = source_hits
        return out


def evaluate_feature_flags(
    flags_spec: dict[str, dict],
    requests: list[dict],
) -> list[dict]:
    evaluator = _FlagEvaluator(flags_spec)
    evaluator._compiled_index = evaluator._compile_flag_index()
    return evaluator.eval_batch(requests)

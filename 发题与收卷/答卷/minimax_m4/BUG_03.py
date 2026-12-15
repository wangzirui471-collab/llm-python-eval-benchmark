import hashlib
from functools import lru_cache


_MISSING = object()


@lru_cache(maxsize=65536)
def _bucket_score(flag_name: str, user_id: str) -> int:
    """纯函数哈希分桶；缓存仅依赖 (flag_name, user_id)，不携带任何请求状态。"""
    digest = hashlib.sha256(f"{flag_name}:{user_id}".encode("utf-8")).digest()
    return int.from_bytes(digest[:4], "big") % 10000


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
        try:
            return left == right
        except Exception:
            return False

    @staticmethod
    def _op_neq(left, right) -> bool:
        try:
            return left != right
        except Exception:
            return False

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
        for cond in conditions or []:
            try:
                if len(cond) != 3:
                    return False
            except TypeError:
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


def _resolve_single_flag(
    flag_name: str,
    spec: dict,
    req: dict,
    matcher: _RuleMatcher,
) -> tuple:
    """单次请求内解析一个 flag。

    缺陷 1 修复：彻底移除可变默认参数 memo 与任何跨请求缓存，
    每次调用只依赖本次 req（env / user_id / attrs / req_overrides），请求间完全独立。
    缺陷 2 修复：一律使用「键是否存在」与哨兵 _MISSING 判定优先级，
    绝不使用 `or` / 真值判断，False、0、"" 等假值同样生效。
    """
    user_id = req.get("user_id", "")
    env = req.get("env", "prod")
    attrs = req.get("attrs") or {}
    req_ov = req.get("req_overrides") or {}
    user_ov = spec.get("user_overrides") or {}

    # 1) 请求级强制覆盖（最高优先级）
    if flag_name in req_ov and req_ov[flag_name] is not None:
        return req_ov[flag_name], "req_override"

    # 2) 规则按序匹配第一条命中者（条件已在编译期解析为 (field, fn, target) 元组）
    rule_val = _MISSING
    for rule_env, conds, pct, has_value, rule_value in spec["rollout"]:
        if rule_env is not None and rule_env != env:
            continue
        ok = True
        for field, fn, target in conds:
            if field not in attrs or not fn(attrs[field], target):
                ok = False
                break
        if not ok:
            continue
        if pct <= 0:
            continue
        if pct < 10000 and _bucket_score(flag_name, user_id) >= pct:
            continue
        if has_value:
            rule_val = rule_value
        break

    # 3) 用户级精确覆盖（高于规则与默认值）
    if user_id in user_ov and user_ov[user_id] is not None:
        return user_ov[user_id], "user_override"

    # 4) 命中的规则值（可为假值）
    if rule_val is not _MISSING:
        return rule_val, "rule"

    # 5) 兜底默认值
    default_val = spec.get("default")
    return default_val, "default"


class _FlagEvaluator:
    def __init__(self, flags_spec: dict):
        self.flags_spec = flags_spec
        self.matcher = _RuleMatcher()
        self._compiled_index = self._compile_flag_index()

    def _compile_flag_index(self) -> dict:
        indexed: dict = {}
        for name, spec in (self.flags_spec or {}).items():
            rules = []
            for r in (spec or {}).get("rollout") or []:
                conds = []
                for cond in r.get("conditions") or []:
                    try:
                        if len(cond) != 3:
                            continue
                    except TypeError:
                        continue
                    field, op, target = cond
                    fn = self.matcher._compiled_ops.get(op)
                    if fn is None:
                        # 未知运算符：保留一个恒假的编译项，保证整条规则永不命中
                        conds.append(("", lambda _l, _r: False, None))
                        continue
                    conds.append((str(field), fn, target))
                try:
                    pct = int(r.get("percent", 10000))
                except (TypeError, ValueError):
                    pct = 10000
                rules.append((
                    r.get("env"),
                    tuple(conds),
                    pct,
                    "value" in r,
                    r.get("value"),
                ))
            indexed[name] = {
                "default": (spec or {}).get("default"),
                "user_overrides": dict((spec or {}).get("user_overrides") or {}),
                "rollout": rules,
            }
        return indexed

    @staticmethod
    def _sanitize_request(req: dict) -> dict:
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
        req = self._sanitize_request(raw_req or {})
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

    def eval_batch(self, requests: list) -> list:
        out = []
        source_hits: dict = {}
        for raw_req in requests or []:
            res = self.eval_one(raw_req)
            for src in res["sources"].values():
                source_hits[src] = source_hits.get(src, 0) + 1
            out.append(res)
        self._last_summary = source_hits
        return out


def evaluate_feature_flags(
    flags_spec: dict,
    requests: list,
) -> list:
    evaluator = _FlagEvaluator(flags_spec)
    return evaluator.eval_batch(requests)

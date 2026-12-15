# -*- coding: utf-8 -*-
"""工程实践类题目（ENG_01 ~ ENG_10）。"""

PROBLEMS = []


def add(**kw):
    kw.setdefault("category", "Engineering")
    kw.setdefault("buggy_code", "")
    PROBLEMS.append(kw)


# ---------------------------------------------------------------- ENG_01
add(
    id="ENG_01", difficulty="Easy", title="键值配置文件解析", entry_point="parse_kv_config",
    prompt=r'''请实现函数：

def parse_kv_config(text: str) -> dict[str, str]:

把"键=值"格式的配置文本解析为字典。规则：
1. 按行处理；每行先去掉首尾空白；空行、以 # 开头的注释行直接忽略；不支持行内注释（值里的 # 属于值本身）。
2. 每个有效行必须含有等号，以"第一个等号"为界：左边去首尾空白为键，右边去首尾空白为值，值中可以再含等号。
3. 若值的长度 >= 2，且被相同的一对引号（双引号或单引号）包裹，则去掉这对引号，引号内的空白原样保留。
4. 同一个键重复出现时，后面的覆盖前面的。
5. 没有等号的有效行，或键为空的行，抛出 ValueError。
约束：最多 2 * 10^5 行，需在 2 秒内完成。

示例：
parse_kv_config("a=1\nb = two\n") -> {"a": "1", "b": "two"}
parse_kv_config("url=http://x/?a=b&c=d") -> {"url": "http://x/?a=b&c=d"}
parse_kv_config('name = " hi "') -> {"name": " hi "}
parse_kv_config("novalue") -> 抛出 ValueError''',
    reference_solution=r'''def parse_kv_config(text: str) -> dict[str, str]:
    result: dict[str, str] = {}
    for lineno, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            raise ValueError(f"第 {lineno} 行缺少等号: {raw!r}")
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if not key:
            raise ValueError(f"第 {lineno} 行键为空: {raw!r}")
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        result[key] = value
    return result
''',
    test_code=r'''def _raises(func, arg):
    try:
        func(arg)
    except ValueError:
        return True
    return False


def run_basic_tests(func):
    assert func("a=1\nb = two\n") == {"a": "1", "b": "two"}
    assert func("# c\n\nurl=http://x/?a=b&c=d") == {"url": "http://x/?a=b&c=d"}
    assert func('name = " hi "\nk=\'v\'') == {"name": " hi ", "k": "v"}


def run_edge_tests(func):
    assert func("") == {}
    assert func("a=1\na=2") == {"a": "2"}
    assert func("k=") == {"k": ""}
    assert func('k="') == {"k": '"'}
    assert _raises(func, "novalue")
    assert _raises(func, "=x")


def run_perf_test(func):
    lines = []
    for i in range(200000):
        lines.append(f"key{i} = value{i}")
        if i % 10 == 0:
            lines.append("# comment")
    res = func("\n".join(lines))
    assert len(res) == 200000 and res["key5"] == "value5"
''',
)

# ---------------------------------------------------------------- ENG_02
add(
    id="ENG_02", difficulty="Easy", title="字节数人性化显示", entry_point="format_bytes",
    prompt=r'''请实现函数：

def format_bytes(n: int) -> str:

把字节数转换为人类易读的字符串，进制为 1024。规则：
1. n < 0 时抛出 ValueError；
2. n < 1024 时，输出 "<n> B"（整数，无小数点），例如 "0 B"、"1023 B"；
3. 否则选择满足 n >= 1024**k 的最大 k（单位依次为 KB、MB、GB、TB、PB，最大到 PB，超过时仍用 PB），
   输出 n / 1024**k 保留 1 位小数，再加空格和单位，例如 "1.0 KB"；
4. 输出格式严格为 f"{数值:.1f} {单位}"。
约束：需在 2 秒内完成 2 * 10^5 次调用。

示例：
format_bytes(0) -> "0 B"
format_bytes(1023) -> "1023 B"
format_bytes(1024) -> "1.0 KB"
format_bytes(1536) -> "1.5 KB"
format_bytes(1048576) -> "1.0 MB"
format_bytes(2000 * 1024**5) -> "2000.0 PB"''',
    reference_solution=r'''def format_bytes(n: int) -> str:
    if n < 0:
        raise ValueError("字节数不能为负")
    if n < 1024:
        return f"{n} B"
    units = ["KB", "MB", "GB", "TB", "PB"]
    k = 1
    while k < len(units) and n >= 1024 ** (k + 1):
        k += 1
    return f"{n / 1024 ** k:.1f} {units[k - 1]}"
''',
    test_code=r'''def run_basic_tests(func):
    assert func(0) == "0 B"
    assert func(1023) == "1023 B"
    assert func(1536) == "1.5 KB"


def run_edge_tests(func):
    assert func(1024) == "1.0 KB"
    assert func(1048576) == "1.0 MB"
    assert func(2000 * 1024 ** 5) == "2000.0 PB"
    try:
        func(-1)
    except ValueError:
        pass
    else:
        raise AssertionError("负数应抛出 ValueError")


def run_perf_test(func):
    for i in range(200000):
        func(i * 12345)
    assert func(3 * 1024 ** 3) == "3.0 GB"
''',
)

# ---------------------------------------------------------------- ENG_03
add(
    id="ENG_03", difficulty="Easy", title="敏感信息脱敏", entry_point="mask_sensitive",
    prompt=r'''请实现函数：

def mask_sensitive(text: str) -> str:

对文本中的邮箱和手机号脱敏，其余内容保持不变。规则：
1. 邮箱：匹配正则 [A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+ 的片段。脱敏方式：保留本地部分（@ 之前）的第一个字符，其余用固定的 "***" 代替，域名原样保留，例如 alice@example.com -> a***@example.com。
2. 手机号：中国大陆 11 位手机号，以 1 开头、第二位为 3~9，共 11 位数字，且前后都不能紧邻其他数字（即不能是更长数字串的一部分）。脱敏方式：保留前 3 位和后 4 位，中间 4 位换成 "****"，例如 13812345678 -> 138****5678。
3. 邮箱优先处理：先脱敏邮箱，再脱敏手机号（邮箱本地部分里的数字串不应被当作手机号再处理一次）。
4. 一段文本里可以有任意多个邮箱和手机号。约束：文本长度最大约 10^6，需在 2 秒内完成。

示例：
mask_sensitive("联系 alice@example.com") -> "联系 a***@example.com"
mask_sensitive("电话13812345678。") -> "电话138****5678。"
mask_sensitive("订单号138123456789") -> "订单号138123456789"
mask_sensitive("13800138000@qq.com") -> "1***@qq.com"''',
    reference_solution=r'''import re

_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")
_PHONE = re.compile(r"(?<![0-9])1[3-9][0-9]{9}(?![0-9])")


def mask_sensitive(text: str) -> str:
    def mask_email(m: re.Match) -> str:
        local, domain = m.group(0).split("@", 1)
        return local[0] + "***@" + domain

    def mask_phone(m: re.Match) -> str:
        s = m.group(0)
        return s[:3] + "****" + s[7:]

    return _PHONE.sub(mask_phone, _EMAIL.sub(mask_email, text))
''',
    test_code=r'''def run_basic_tests(func):
    assert func("联系 alice@example.com") == "联系 a***@example.com"
    assert func("电话13812345678。") == "电话138****5678。"
    assert func("bob.smith+x@mail.co.uk 和 15987654321") == "b***@mail.co.uk 和 159****4321"


def run_edge_tests(func):
    assert func("") == ""
    assert func("订单号138123456789，编号21345678901") == "订单号138123456789，编号21345678901"
    assert func("13800138000@qq.com") == "1***@qq.com"
    assert func("13812345678,13912345678") == "138****5678,139****5678"


def run_perf_test(func):
    text = "联系 alice@example.com 或 13812345678；" * 20000
    res = func(text)
    assert res.startswith("联系 a***@example.com 或 138****5678；")
    assert len(res) < len(text)
''',
)

# ---------------------------------------------------------------- ENG_04
add(
    id="ENG_04", difficulty="Medium", title="日志服务错误率统计", entry_point="summarize_logs",
    prompt=r'''请实现函数：

def summarize_logs(lines: list[str]) -> dict[str, dict]:

统计每个服务的日志条数与错误率。合法日志行的格式必须完整匹配：

YYYY-MM-DD HH:MM:SS [LEVEL] service: message

其中 LEVEL 只能是大写的 DEBUG、INFO、WARN、ERROR 之一；service 由字母、数字、下划线、点、连字符组成；冒号后必须有一个空格，message 可以为空。
格式不合法的行直接忽略（不报错）。对每个出现过的服务返回：
{"total": 总条数, "errors": ERROR 级别条数, "error_rate": errors / total 四舍五入保留 4 位小数（float）}
返回字典的键为服务名。没有合法行时返回空字典。行尾的换行符 \n、\r\n 不影响匹配。
约束：行数最大 2 * 10^5，需在 2 秒内完成。

示例：
summarize_logs(["2024-05-01 12:00:01 [INFO] api: started", "2024-05-01 12:00:02 [ERROR] api: boom", "2024-05-01 12:00:03 [WARN] db: slow", "2024-05-01 12:00:04 [INFO] api: ok"])
-> {"api": {"total": 3, "errors": 1, "error_rate": 0.3333}, "db": {"total": 1, "errors": 0, "error_rate": 0.0}}''',
    reference_solution=r'''import re

_LOG = re.compile(
    r"^[0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2}:[0-9]{2} "
    r"\[(DEBUG|INFO|WARN|ERROR)\] ([A-Za-z0-9_.-]+): (.*)$"
)


def summarize_logs(lines: list[str]) -> dict[str, dict]:
    stats: dict[str, list[int]] = {}
    for line in lines:
        m = _LOG.match(line.rstrip("\r\n"))
        if m is None:
            continue
        level, service = m.group(1), m.group(2)
        entry = stats.setdefault(service, [0, 0])
        entry[0] += 1
        if level == "ERROR":
            entry[1] += 1
    return {
        svc: {"total": t, "errors": e, "error_rate": round(e / t, 4)}
        for svc, (t, e) in stats.items()
    }
''',
    test_code=r'''def run_basic_tests(func):
    lines = [
        "2024-05-01 12:00:01 [INFO] api: started",
        "2024-05-01 12:00:02 [ERROR] api: boom",
        "2024-05-01 12:00:03 [WARN] db: slow",
        "2024-05-01 12:00:04 [INFO] api: ok",
    ]
    assert func(lines) == {
        "api": {"total": 3, "errors": 1, "error_rate": 0.3333},
        "db": {"total": 1, "errors": 0, "error_rate": 0.0},
    }
    assert func(["2024-01-01 00:00:00 [ERROR] x.y-z_1: a\n"]) == {
        "x.y-z_1": {"total": 1, "errors": 1, "error_rate": 1.0}}
    assert func(["2024-01-01 00:00:00 [ERROR] a: m", "2024-01-01 00:00:01 [ERROR] a: n",
                 "2024-01-01 00:00:02 [DEBUG] a: o"])["a"]["error_rate"] == 0.6667


def run_edge_tests(func):
    assert func([]) == {}
    assert func(["garbage", "2024-01-01 00:00:00 [error] a: m", "2024-1-1 00:00:00 [INFO] a: m",
                 "2024-01-01 00:00:00 [INFO] a:m", "2024-01-01 00:00:00 [FATAL] a: m"]) == {}
    assert func(["2024-05-01 12:00:01 [ERROR] db: "]) == {
        "db": {"total": 1, "errors": 1, "error_rate": 1.0}}


def run_perf_test(func):
    lines = []
    for i in range(200000):
        level = "ERROR" if i % 5 == 0 else "INFO"
        lines.append(f"2024-05-01 12:00:01 [{level}] svc{i % 50}: message number {i}")
    res = func(lines)
    assert len(res) == 50
    assert sum(v["total"] for v in res.values()) == 200000
''',
)

# ---------------------------------------------------------------- ENG_05
add(
    id="ENG_05", difficulty="Medium", title="滑动窗口限流", entry_point="rate_limit_decisions",
    prompt=r'''请实现函数：

def rate_limit_decisions(timestamps: list[float], limit: int, window: float) -> list[bool]:

模拟"滑动窗口限流器"。timestamps 是按时间非递减排列的请求到达时刻。对每个请求依次判定是否放行：
- 若在时间区间 (t - window, t]（左开右闭）内，已经被"放行"的请求数 < limit，则放行本次请求（True），并记入已放行请求；
- 否则拒绝（False）；被拒绝的请求不计入已放行请求。
特殊规则：
- window <= 0 时抛出 ValueError；
- limit < 1 时，所有请求都被拒绝；
- 空输入返回空列表。
约束：请求数最大 3 * 10^5，需在 2 秒内完成。

示例：
rate_limit_decisions([0, 1, 2, 3, 10], 2, 5) -> [True, True, False, False, True]
rate_limit_decisions([0, 5], 1, 5) -> [True, True]        # 恰好相隔一个窗口，旧请求已滑出
rate_limit_decisions([1, 1, 1], 2, 3) -> [True, True, False]''',
    reference_solution=r'''from collections import deque


def rate_limit_decisions(timestamps: list[float], limit: int, window: float) -> list[bool]:
    if window <= 0:
        raise ValueError("window 必须为正")
    if limit < 1:
        return [False] * len(timestamps)
    allowed: deque = deque()
    result: list[bool] = []
    for t in timestamps:
        while allowed and allowed[0] <= t - window:
            allowed.popleft()
        if len(allowed) < limit:
            allowed.append(t)
            result.append(True)
        else:
            result.append(False)
    return result
''',
    test_code=r'''def run_basic_tests(func):
    assert func([0, 1, 2, 3, 10], 2, 5) == [True, True, False, False, True]
    assert func([0, 5], 1, 5) == [True, True]
    assert func([0.0, 0.5, 1.0], 1, 1.0) == [True, False, True]


def run_edge_tests(func):
    assert func([], 3, 1) == []
    assert func([1, 1, 1], 2, 3) == [True, True, False]
    assert func([1, 2, 3], 0, 10) == [False, False, False]
    try:
        func([1], 1, 0)
    except ValueError:
        pass
    else:
        raise AssertionError("window=0 应抛出 ValueError")


def run_perf_test(func):
    ts = [i // 10 for i in range(300000)]
    res = func(ts, 5, 3)
    assert len(res) == 300000 and res[0] is True
    assert sum(res) > 0
''',
)

# ---------------------------------------------------------------- ENG_06
add(
    id="ENG_06", difficulty="Medium", title="语义化版本排序", entry_point="semver_sort",
    prompt=r'''请实现函数：

def semver_sort(versions: list[str]) -> list[str]:

按"语义化版本 2.0.0"的优先级规则，对版本号字符串做升序排序，返回新列表（保持原字符串不变，不修改输入）。
版本号格式：MAJOR.MINOR.PATCH[-预发布标识][+构建元数据]
- MAJOR、MINOR、PATCH 为十进制非负整数，不允许前导零（0 本身合法）；
- 预发布标识由一个或多个以点分隔的标识符组成，标识符只含 [0-9A-Za-z-]，不能为空；纯数字标识符不允许前导零；
- 构建元数据由点分隔的标识符组成，只含 [0-9A-Za-z-]，不能为空；
- 任何不符合格式的字符串，抛出 ValueError。
优先级比较规则：
1. 依次比较 MAJOR、MINOR、PATCH（按数值比较，1.10.0 > 1.2.0）；
2. 有预发布标识的版本，低于相同 MAJOR.MINOR.PATCH 的正式版本；
3. 两个预发布标识之间按"."分段逐段比较：纯数字段按数值比较；含字母或连字符的段按 ASCII 字典序比较；纯数字段低于非纯数字段；若前面各段都相等，则段数少的优先级更低；
4. 构建元数据不参与比较；优先级相同的版本保持输入中的相对顺序（稳定排序）。
约束：版本数最大 10^5，需在 2 秒内完成。

示例：
semver_sort(["1.0.0", "1.0.0-rc.1", "1.0.0-beta.11", "1.0.0-beta.2", "1.0.0-alpha"])
-> ["1.0.0-alpha", "1.0.0-beta.2", "1.0.0-beta.11", "1.0.0-rc.1", "1.0.0"]
semver_sort(["1.10.0", "1.2.0", "1.2.10", "1.2.9"]) -> ["1.2.0", "1.2.9", "1.2.10", "1.10.0"]
semver_sort(["1.0"]) -> 抛出 ValueError''',
    reference_solution=r'''import re

_SEMVER = re.compile(
    r"^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)"
    r"(?:-((?:0|[1-9][0-9]*|[0-9]*[A-Za-z-][0-9A-Za-z-]*)"
    r"(?:\.(?:0|[1-9][0-9]*|[0-9]*[A-Za-z-][0-9A-Za-z-]*))*))?"
    r"(?:\+([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?$"
)


def _key(version: str):
    m = _SEMVER.match(version)
    if m is None:
        raise ValueError(f"非法版本号: {version!r}")
    major, minor, patch = int(m.group(1)), int(m.group(2)), int(m.group(3))
    pre = m.group(4)
    if pre is None:
        pre_key = (1,)
    else:
        parts = tuple((0, int(p), "") if p.isdigit() else (1, 0, p) for p in pre.split("."))
        pre_key = (0, parts)
    return (major, minor, patch, pre_key)


def semver_sort(versions: list[str]) -> list[str]:
    keyed = [(_key(v), v) for v in versions]
    keyed.sort(key=lambda kv: kv[0])
    return [v for _, v in keyed]
''',
    test_code=r'''def _raises(func, arg):
    try:
        func(arg)
    except ValueError:
        return True
    return False


def run_basic_tests(func):
    ordered = ["1.0.0-alpha", "1.0.0-alpha.1", "1.0.0-alpha.beta", "1.0.0-beta",
               "1.0.0-beta.2", "1.0.0-beta.11", "1.0.0-rc.1", "1.0.0"]
    assert func(ordered[::-1]) == ordered
    assert func(["1.10.0", "1.2.0", "1.2.10", "1.2.9"]) == ["1.2.0", "1.2.9", "1.2.10", "1.10.0"]
    assert func(["1.0.0+b", "1.0.0+a", "0.9.9"]) == ["0.9.9", "1.0.0+b", "1.0.0+a"]


def run_edge_tests(func):
    assert func([]) == []
    assert func(["2.0.0-1", "2.0.0-alpha", "2.0.0-0"]) == ["2.0.0-0", "2.0.0-1", "2.0.0-alpha"]
    assert _raises(func, ["1.0"])
    assert _raises(func, ["01.0.0"])
    assert _raises(func, ["1.0.0-01"])
    assert _raises(func, ["1.0.0-"])
    original = ["1.0.1", "1.0.0"]
    func(original)
    assert original == ["1.0.1", "1.0.0"]


def run_perf_test(func):
    versions = []
    for i in range(100000):
        v = f"{i % 50}.{i % 97}.{i % 13}"
        if i % 3 == 0:
            v += f"-rc.{i % 7}"
        versions.append(v)
    res = func(versions)
    assert len(res) == 100000
    assert res[0].startswith("0.0.0")
''',
)

# ---------------------------------------------------------------- ENG_07
add(
    id="ENG_07", difficulty="Medium", title="依赖安装顺序解析", entry_point="resolve_dependencies",
    prompt=r'''请实现函数：

def resolve_dependencies(packages: dict[str, list[str]], targets: list[str]) -> list[str]:

packages 描述每个软件包所依赖的包（packages[x] 是 x 直接依赖的包名列表）。targets 是需要安装的目标包列表。
返回完整的安装顺序列表：包含所有目标包及其直接、间接依赖，每个包只出现一次，并且任何包都排在依赖它的包之前。
为保证结果唯一，请按如下规则生成顺序（深度优先、后序输出）：
1. 依次处理 targets 中的每个包（保持给定顺序）；已安装过的包直接跳过；
2. 处理某个包时，先按"包名字典序从小到大"依次处理它的所有依赖（重复的依赖只处理一次），全部依赖处理完后，再把该包本身加入结果。
错误处理（均抛出 ValueError）：
- 目标包或依赖包不在 packages 的键中；
- 在需要处理的依赖链上出现循环依赖（含自己依赖自己）。
约束：包数量最大 5 * 10^4，依赖链可能很深（请避免递归导致栈溢出），需在 2 秒内完成。

示例：
packages = {"app": ["web", "db"], "web": ["http"], "db": [], "http": []}
resolve_dependencies(packages, ["app"]) -> ["db", "http", "web", "app"]
resolve_dependencies(packages, ["web", "db"]) -> ["http", "web", "db"]
resolve_dependencies({"a": ["b"], "b": ["a"]}, ["a"]) -> 抛出 ValueError''',
    reference_solution=r'''def resolve_dependencies(packages: dict[str, list[str]], targets: list[str]) -> list[str]:
    state: dict[str, int] = {}  # 1 = 正在处理, 2 = 已完成
    order: list[str] = []

    def deps_of(name: str):
        return iter(sorted(set(packages[name])))

    for target in targets:
        if target not in packages:
            raise ValueError(f"未知的包: {target!r}")
        if state.get(target) == 2:
            continue
        state[target] = 1
        stack = [(target, deps_of(target))]
        while stack:
            node, it = stack[-1]
            for dep in it:
                if dep not in packages:
                    raise ValueError(f"未知的依赖: {dep!r}")
                st = state.get(dep)
                if st == 1:
                    raise ValueError(f"存在循环依赖: {dep!r}")
                if st is None:
                    state[dep] = 1
                    stack.append((dep, deps_of(dep)))
                    break
            else:
                state[node] = 2
                order.append(node)
                stack.pop()
    return order
''',
    test_code=r'''def _raises(func, *args):
    try:
        func(*args)
    except ValueError:
        return True
    return False


def run_basic_tests(func):
    pk = {"app": ["web", "db"], "web": ["http"], "db": [], "http": []}
    assert func(pk, ["app"]) == ["db", "http", "web", "app"]
    assert func(pk, ["web", "db"]) == ["http", "web", "db"]
    assert func(pk, ["db", "db", "db"]) == ["db"]


def run_edge_tests(func):
    assert func({"a": []}, []) == []
    assert _raises(func, {"a": ["zzz"]}, ["a"])
    assert _raises(func, {"a": []}, ["nope"])
    assert _raises(func, {"a": ["b"], "b": ["a"]}, ["a"])
    assert _raises(func, {"a": ["a"]}, ["a"])
    assert func({"a": ["b", "b"], "b": [], "c": ["c"]}, ["a"]) == ["b", "a"]


def run_perf_test(func):
    n = 50000
    pk = {f"p{i}": [f"p{i + 1}"] for i in range(n - 1)}
    pk[f"p{n - 1}"] = []
    res = func(pk, ["p0"])
    assert len(res) == n and res[0] == f"p{n - 1}" and res[-1] == "p0"
''',
)

# ---------------------------------------------------------------- ENG_08
add(
    id="ENG_08", difficulty="Hard", title="四则运算表达式求值", entry_point="evaluate_expression",
    prompt=r'''请实现函数（不得使用 eval、exec、ast.literal_eval、compile 等直接执行字符串的方式）：

def evaluate_expression(expr: str) -> int | float:

计算算术表达式的值。支持：
- 数字：非负整数（如 12）或带小数的数（如 3.14，小数点两侧都必须有数字）；整数字面量按 int 处理，含小数点的按 float 处理；
- 二元运算符 + - * / **，其中 / 为真除法（与 Python 一致）；
- 一元正负号 + 和 -，可以连续出现（如 --3）；
- 圆括号；空白字符可以出现在任意记号之间，应被忽略。
优先级与结合性与 Python 完全一致：** 优先级高于一元负号（-2**2 == -4），且 ** 右结合（2**3**2 == 512），** 的指数部分允许带一元符号（2**-1 == 0.5）；* 和 / 左结合；+ 和 - 左结合；
结果的数值类型与 Python 对应运算一致（例如 7/2 == 3.5，2**3 == 8）。
错误处理：
- 表达式为空、含非法字符、括号不匹配、缺少操作数或多余记号（如 "1+"、"(1+2"、"1 2"、"2 $ 3"）：抛出 ValueError；
- 除数为 0：直接让 ZeroDivisionError 抛出（不要转换为其他异常）。
约束：表达式长度最大 2 * 10^5 个字符，括号嵌套深度不超过 100，保证指数不会产生巨大的数，需在 2 秒内完成。

示例：
evaluate_expression("1+2*3") -> 7
evaluate_expression("(1+2)*3") -> 9
evaluate_expression("-2**2") -> -4
evaluate_expression("2**3**2") -> 512
evaluate_expression("10/4*2") -> 5.0
evaluate_expression("1+") -> 抛出 ValueError''',
    reference_solution=r'''import re

_TOKEN = re.compile(r"\s*(?:([0-9]+\.[0-9]+|[0-9]+)|(\*\*|[-+*/()]))")


def _tokenize(expr: str) -> list[tuple[str, object]]:
    tokens: list[tuple[str, object]] = []
    pos, n = 0, len(expr)
    while pos < n:
        m = _TOKEN.match(expr, pos)
        if m is None:
            if expr[pos:].strip() == "":
                break
            raise ValueError(f"非法字符，位置 {pos}")
        if m.group(1) is not None:
            text = m.group(1)
            tokens.append(("num", float(text) if "." in text else int(text)))
        else:
            tokens.append(("op", m.group(2)))
        pos = m.end()
    return tokens


class _Parser:
    def __init__(self, tokens):
        self.tokens = tokens
        self.pos = 0

    def _peek_op(self):
        if self.pos < len(self.tokens):
            kind, val = self.tokens[self.pos]
            if kind == "op":
                return val
        return None

    def parse(self):
        if not self.tokens:
            raise ValueError("表达式为空")
        value = self._expr()
        if self.pos != len(self.tokens):
            raise ValueError("多余的记号")
        return value

    def _expr(self):
        value = self._term()
        while self._peek_op() in ("+", "-"):
            op = self.tokens[self.pos][1]
            self.pos += 1
            rhs = self._term()
            value = value + rhs if op == "+" else value - rhs
        return value

    def _term(self):
        value = self._unary()
        while self._peek_op() in ("*", "/"):
            op = self.tokens[self.pos][1]
            self.pos += 1
            rhs = self._unary()
            value = value * rhs if op == "*" else value / rhs
        return value

    def _unary(self):
        op = self._peek_op()
        if op in ("+", "-"):
            self.pos += 1
            value = self._unary()
            return -value if op == "-" else value
        return self._power()

    def _power(self):
        base = self._atom()
        if self._peek_op() == "**":
            self.pos += 1
            exponent = self._unary()
            return base ** exponent
        return base

    def _atom(self):
        if self.pos >= len(self.tokens):
            raise ValueError("缺少操作数")
        kind, val = self.tokens[self.pos]
        if kind == "num":
            self.pos += 1
            return val
        if val == "(":
            self.pos += 1
            value = self._expr()
            if self._peek_op() != ")":
                raise ValueError("括号不匹配")
            self.pos += 1
            return value
        raise ValueError(f"意外的运算符 {val!r}")


def evaluate_expression(expr: str) -> int | float:
    return _Parser(_tokenize(expr)).parse()
''',
    test_code=r'''def _raises(exc, func, arg):
    try:
        func(arg)
    except exc:
        return True
    except Exception:
        return False
    return False


def run_basic_tests(func):
    assert func("1+2*3") == 7
    assert func("(1+2)*3") == 9
    assert func("2 * (3 + 4) - 5") == 9
    assert func("-2**2") == -4
    assert func("2**3**2") == 512
    assert func("10/4*2") == 5.0
    assert func("7/2") == 3.5


def run_edge_tests(func):
    assert func("--3") == 3
    assert func("2**-1") == 0.5
    assert func(" 12 ") == 12
    assert func("1.5+2.5") == 4.0
    assert _raises(ValueError, func, "")
    assert _raises(ValueError, func, "1+")
    assert _raises(ValueError, func, "(1+2")
    assert _raises(ValueError, func, "1+2)")
    assert _raises(ValueError, func, "1 2")
    assert _raises(ValueError, func, "2 $ 3")
    assert _raises(ValueError, func, "1.+2")
    assert _raises(ZeroDivisionError, func, "1/0")


def run_perf_test(func):
    expr = "+".join(["12*3-4/2"] * 20000)
    assert func(expr) == 680000
''',
)

# ---------------------------------------------------------------- ENG_09
add(
    id="ENG_09", difficulty="Hard", title="JSON补丁应用", entry_point="apply_json_patch",
    prompt=r'''请实现函数：

def apply_json_patch(doc: object, patch: list[dict]) -> object:

实现 RFC 6902（JSON Patch）的子集。doc 是由 dict、list、str、int、float、bool、None 组成的 JSON 数据；patch 是操作列表，按顺序依次应用，返回应用后的新文档。
要求：不得修改传入的 doc 和 patch（返回值与它们不共享可变子对象）；任何一步失败都抛出 ValueError（此时同样不得修改 doc）。
路径采用 JSON Pointer 语法：空字符串 "" 指整个文档；否则必须以 "/" 开头，以 "/" 分段；段中 "~1" 表示 "/"，"~0" 表示 "~"（先还原 ~1，再还原 ~0）。
数组下标必须是不含前导零的十进制非负整数（"0" 合法，"01" 不合法）。

支持的操作（op）：
- add：{"op":"add","path":P,"value":V}。P 指向对象时，设置或覆盖该键（父级必须存在）；指向数组元素时，在该下标插入（后面的元素后移），下标可等于数组长度，路径末段为 "-" 表示追加到数组末尾；P 为 "" 时用 V 替换整个文档。
- remove：{"op":"remove","path":P}。目标必须存在，删除之；不能删除根文档；数组下标必须在范围内（"-" 不合法）。
- replace：{"op":"replace","path":P,"value":V}。目标必须已存在，替换其值；P 为 "" 时替换整个文档。
- move：{"op":"move","from":F,"path":P}。先从 F 移除值，再把它 add 到 P；若 P 是 F 的真子路径（即 P 在 F 指向的值内部）则非法。
- copy：{"op":"copy","from":F,"path":P}。把 F 处的值深拷贝后 add 到 P。
- test：{"op":"test","path":P,"value":V}。目标值必须与 V 相等，否则失败；比较时要区分布尔值与数字（True 不等于 1，False 不等于 0）。
任何未知操作、缺少必要字段、路径不存在、下标越界等情况均抛出 ValueError。
约束：数组最大 10^5 个元素，操作数最大 10^5，需在 2 秒内完成。

示例：
apply_json_patch({"a": 1, "b": [1, 2, 3]}, [{"op":"add","path":"/c","value":3}, {"op":"replace","path":"/a","value":10}, {"op":"add","path":"/b/1","value":99}, {"op":"remove","path":"/b/0"}])
-> {"a": 10, "b": [99, 2, 3], "c": 3}
apply_json_patch({"a/b": 1}, [{"op":"replace","path":"/a~1b","value":5}]) -> {"a/b": 5}
apply_json_patch({"a": True}, [{"op":"test","path":"/a","value":1}]) -> 抛出 ValueError''',
    reference_solution=r'''import copy
import re

_IDX = re.compile(r"0|[1-9][0-9]*")


def _decode(path: str) -> list[str]:
    if not isinstance(path, str):
        raise ValueError("path 必须是字符串")
    if path == "":
        return []
    if not path.startswith("/"):
        raise ValueError(f"非法路径: {path!r}")
    return [p.replace("~1", "/").replace("~0", "~") for p in path[1:].split("/")]


def _index(token: str, length: int, allow_end: bool) -> int:
    if token == "-":
        if allow_end:
            return length
        raise ValueError("'-' 在此处不合法")
    if not _IDX.fullmatch(token):
        raise ValueError(f"非法数组下标: {token!r}")
    idx = int(token)
    if idx > (length if allow_end else length - 1):
        raise ValueError(f"数组下标越界: {token!r}")
    return idx


def _step(cur, token: str):
    if isinstance(cur, dict):
        if token not in cur:
            raise ValueError(f"键不存在: {token!r}")
        return cur[token]
    if isinstance(cur, list):
        return cur[_index(token, len(cur), False)]
    raise ValueError("路径穿过了非容器值")


def _get(doc, tokens: list[str]):
    cur = doc
    for tok in tokens:
        cur = _step(cur, tok)
    return cur


def _parent(doc, tokens: list[str]):
    cur = doc
    for tok in tokens[:-1]:
        cur = _step(cur, tok)
    return cur


def _add(doc, tokens: list[str], value):
    if not tokens:
        return value
    parent = _parent(doc, tokens)
    last = tokens[-1]
    if isinstance(parent, dict):
        parent[last] = value
    elif isinstance(parent, list):
        parent.insert(_index(last, len(parent), True), value)
    else:
        raise ValueError("父级不是容器")
    return doc


def _remove(doc, tokens: list[str]):
    if not tokens:
        raise ValueError("不能删除根文档")
    parent = _parent(doc, tokens)
    last = tokens[-1]
    if isinstance(parent, dict):
        if last not in parent:
            raise ValueError(f"键不存在: {last!r}")
        return doc, parent.pop(last)
    if isinstance(parent, list):
        return doc, parent.pop(_index(last, len(parent), False))
    raise ValueError("父级不是容器")


def _equal(a, b) -> bool:
    if isinstance(a, bool) or isinstance(b, bool):
        return isinstance(a, bool) and isinstance(b, bool) and a == b
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(_equal(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(_equal(x, y) for x, y in zip(a, b))
    if isinstance(a, (dict, list)) or isinstance(b, (dict, list)):
        return False
    return a == b


def _apply_one(doc, op: dict):
    kind = op["op"]
    tokens = _decode(op["path"])
    if kind == "add":
        return _add(doc, tokens, copy.deepcopy(op["value"]))
    if kind == "remove":
        return _remove(doc, tokens)[0]
    if kind == "replace":
        value = copy.deepcopy(op["value"])
        if not tokens:
            return value
        _get(doc, tokens)  # 必须已存在
        parent = _parent(doc, tokens)
        last = tokens[-1]
        if isinstance(parent, dict):
            parent[last] = value
        else:
            parent[_index(last, len(parent), False)] = value
        return doc
    if kind == "move":
        frm = _decode(op["from"])
        if len(tokens) > len(frm) and tokens[:len(frm)] == frm:
            raise ValueError("不能把值移动到它自己的内部")
        doc, value = _remove(doc, frm)
        return _add(doc, tokens, value)
    if kind == "copy":
        frm = _decode(op["from"])
        return _add(doc, tokens, copy.deepcopy(_get(doc, frm)))
    if kind == "test":
        if not _equal(_get(doc, tokens), op["value"]):
            raise ValueError("test 操作失败")
        return doc
    raise ValueError(f"未知操作: {kind!r}")


def apply_json_patch(doc: object, patch: list[dict]) -> object:
    result = copy.deepcopy(doc)
    for op in patch:
        try:
            result = _apply_one(result, op)
        except (KeyError, IndexError, TypeError, AttributeError) as exc:
            raise ValueError(f"补丁操作无效: {op!r}") from exc
    return result
''',
    test_code=r'''def _raises(func, doc, patch):
    try:
        func(doc, patch)
    except ValueError:
        return True
    return False


def run_basic_tests(func):
    doc = {"a": 1, "b": [1, 2, 3]}
    patch = [
        {"op": "add", "path": "/c", "value": 3},
        {"op": "replace", "path": "/a", "value": 10},
        {"op": "add", "path": "/b/1", "value": 99},
        {"op": "remove", "path": "/b/0"},
    ]
    assert func(doc, patch) == {"a": 10, "b": [99, 2, 3], "c": 3}
    doc2 = {"x": {"y": 1}, "l": [1, 2]}
    patch2 = [
        {"op": "move", "from": "/x/y", "path": "/z"},
        {"op": "copy", "from": "/l", "path": "/l2"},
        {"op": "add", "path": "/l/-", "value": 3},
    ]
    assert func(doc2, patch2) == {"x": {}, "z": 1, "l": [1, 2, 3], "l2": [1, 2]}
    doc3 = {"a/b": 1, "m~n": 2}
    patch3 = [{"op": "replace", "path": "/a~1b", "value": 5}, {"op": "test", "path": "/m~0n", "value": 2}]
    assert func(doc3, patch3) == {"a/b": 5, "m~n": 2}


def run_edge_tests(func):
    doc = {"a": [1, {"k": 2}], "t": True}
    snapshot = {"a": [1, {"k": 2}], "t": True}
    out = func(doc, [{"op": "add", "path": "/a/1/k", "value": 9}, {"op": "remove", "path": "/t"}])
    assert out == {"a": [1, {"k": 9}]}
    assert doc == snapshot
    assert func([1], [{"op": "replace", "path": "", "value": [1, 2]}]) == [1, 2]
    assert func({"a": 1}, []) == {"a": 1}
    assert _raises(func, {"a": 1}, [{"op": "test", "path": "/a", "value": 2}])
    assert _raises(func, {"a": True}, [{"op": "test", "path": "/a", "value": 1}])
    assert _raises(func, {"a": 1}, [{"op": "remove", "path": "/nope"}])
    assert _raises(func, {"b": [1, 2]}, [{"op": "add", "path": "/b/5", "value": 0}])
    assert _raises(func, {"b": [1, 2]}, [{"op": "remove", "path": "/b/-"}])
    assert _raises(func, {"b": [1, 2]}, [{"op": "remove", "path": "/b/01"}])
    assert _raises(func, {"a": {"b": 1}}, [{"op": "move", "from": "/a", "path": "/a/c"}])
    assert _raises(func, {"a": 1}, [{"op": "bogus", "path": "/a"}])


def run_perf_test(func):
    doc = {"items": list(range(20000))}
    patch = [{"op": "add", "path": "/items/-", "value": i} for i in range(50000)]
    patch += [{"op": "replace", "path": f"/items/{i}", "value": -i} for i in range(1000)]
    res = func(doc, patch)
    assert len(res["items"]) == 70000
    assert res["items"][999] == -999 and res["items"][69999] == 49999
''',
)

# ---------------------------------------------------------------- ENG_10
add(
    id="ENG_10", difficulty="Hard", title="带依赖的任务调度模拟", entry_point="simulate_scheduler",
    prompt=r'''请实现函数：

def simulate_scheduler(tasks: list[dict], workers: int) -> dict[str, tuple[int, int]]:

模拟一个有依赖关系的任务调度器。tasks 中每个任务是字典：{"id": str, "duration": int, "deps": list[str]}，
id 唯一，duration 为正整数（执行耗时），deps 为必须先完成的任务 id 列表（可能含重复）。共有 workers 个完全相同的工人，每个工人同一时刻只能执行一个任务，任务一旦开始不能中断。
模拟规则：
1. 时间从 0 开始。一个任务当且仅当其所有依赖任务的结束时刻 <= 当前时刻时才是"就绪"的；
2. 在任一时刻，若有空闲工人且存在就绪但未开始的任务，则立即按任务 id 的字典序从小到大依次分配给空闲工人（直到没有空闲工人或没有就绪任务）；
3. 一个任务在时刻 t 开始、耗时 d，则在 t + d 结束，该时刻其工人立即空闲，并可在同一时刻领取新任务；
4. 没有可分配的任务时，时间直接跳到下一个任务结束的时刻。
返回字典：任务 id -> (开始时刻, 结束时刻)。
错误处理（抛出 ValueError）：workers < 1；任务 id 重复；duration <= 0；依赖了不存在的任务；依赖关系存在环（含自依赖）导致部分任务永远无法执行。tasks 为空时返回空字典。
约束：任务数最大 2 * 10^4，需在 2 秒内完成。

示例：
tasks = [{"id":"A","duration":3,"deps":[]}, {"id":"B","duration":2,"deps":[]}, {"id":"C","duration":1,"deps":["A"]}, {"id":"D","duration":2,"deps":["A","B"]}]
simulate_scheduler(tasks, 2) -> {"A": (0, 3), "B": (0, 2), "C": (3, 4), "D": (3, 5)}
simulate_scheduler([{"id":"b","duration":1,"deps":[]}, {"id":"a","duration":2,"deps":[]}, {"id":"c","duration":1,"deps":["a"]}], 1)
-> {"a": (0, 2), "b": (2, 3), "c": (3, 4)}''',
    reference_solution=r'''import heapq


def simulate_scheduler(tasks: list[dict], workers: int) -> dict[str, tuple[int, int]]:
    if workers < 1:
        raise ValueError("workers 必须 >= 1")
    info: dict[str, dict] = {}
    for t in tasks:
        tid = t["id"]
        if tid in info:
            raise ValueError(f"任务 id 重复: {tid!r}")
        if t["duration"] <= 0:
            raise ValueError(f"任务 {tid!r} 的 duration 必须为正")
        info[tid] = t
    indeg: dict[str, int] = {}
    children: dict[str, list[str]] = {}
    for tid, t in info.items():
        deps = set(t["deps"])
        for d in deps:
            if d not in info:
                raise ValueError(f"任务 {tid!r} 依赖了不存在的任务 {d!r}")
            children.setdefault(d, []).append(tid)
        indeg[tid] = len(deps)

    ready = [tid for tid, k in indeg.items() if k == 0]
    heapq.heapify(ready)
    running: list[tuple[int, str]] = []
    free = workers
    now = 0
    result: dict[str, tuple[int, int]] = {}
    while ready or running:
        while ready and free > 0:
            tid = heapq.heappop(ready)
            end = now + info[tid]["duration"]
            result[tid] = (now, end)
            heapq.heappush(running, (end, tid))
            free -= 1
        if not running:
            break
        now = running[0][0]
        while running and running[0][0] == now:
            _, tid = heapq.heappop(running)
            free += 1
            for child in children.get(tid, ()):
                indeg[child] -= 1
                if indeg[child] == 0:
                    heapq.heappush(ready, child)
    if len(result) != len(info):
        raise ValueError("任务依赖存在环")
    return result
''',
    test_code=r'''def _task(tid, duration, deps=()):
    return {"id": tid, "duration": duration, "deps": list(deps)}


def _raises(func, tasks, workers):
    try:
        func(tasks, workers)
    except ValueError:
        return True
    return False


def run_basic_tests(func):
    tasks = [_task("A", 3), _task("B", 2), _task("C", 1, ["A"]), _task("D", 2, ["A", "B"])]
    assert func(tasks, 2) == {"A": (0, 3), "B": (0, 2), "C": (3, 4), "D": (3, 5)}
    tasks2 = [_task("b", 1), _task("a", 2), _task("c", 1, ["a"])]
    assert func(tasks2, 1) == {"a": (0, 2), "b": (2, 3), "c": (3, 4)}
    tasks3 = [_task("x", 5), _task("y", 1), _task("z", 1)]
    assert func(tasks3, 2) == {"x": (0, 5), "y": (0, 1), "z": (1, 2)}


def run_edge_tests(func):
    assert func([], 3) == {}
    assert func([_task("A", 2), _task("B", 1, ["A", "A"])], 5) == {"A": (0, 2), "B": (2, 3)}
    assert _raises(func, [_task("A", 1, ["B"]), _task("B", 1, ["A"])], 2)
    assert _raises(func, [_task("A", 1, ["A"])], 1)
    assert _raises(func, [_task("A", 1, ["ghost"])], 1)
    assert _raises(func, [_task("A", 1)], 0)
    assert _raises(func, [_task("A", 1), _task("A", 2)], 1)
    assert _raises(func, [_task("A", 0)], 1)


def run_perf_test(func):
    import random
    rng = random.Random(31)
    n = 20000
    tasks = []
    for i in range(n):
        deps = []
        if i > 0:
            for _ in range(rng.randint(0, 2)):
                deps.append(f"t{rng.randrange(i):05d}")
        tasks.append(_task(f"t{i:05d}", rng.randint(1, 9), deps))
    res = func(tasks, 8)
    assert len(res) == n
    by_id = {t["id"]: t for t in tasks}
    for tid, (s, e) in res.items():
        t = by_id[tid]
        assert e - s == t["duration"]
        for d in t["deps"]:
            assert res[d][1] <= s
''',
)

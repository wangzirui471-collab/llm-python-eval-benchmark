# -*- coding: utf-8 -*-
"""缺陷修复类题目（BUG_01 ~ BUG_10）。buggy_code 含隐蔽缺陷，reference_solution 为修复后的完整代码。"""

PROBLEMS = []


def add(**kw):
    kw.setdefault("category", "BugFix")
    PROBLEMS.append(kw)


FIX_HINT = "\n\n请修复下方（或随附）代码中的缺陷，保持函数名与签名不变，并输出修复后的完整可运行代码。"

# ---------------------------------------------------------------- BUG_01
add(
    id="BUG_01", difficulty="Easy", title="滑动平均漏算末窗口", entry_point="moving_average",
    prompt=r'''下面的函数用于计算滑动平均，但存在缺陷。正确的函数签名为：

def moving_average(nums: list[float], window: int) -> list[float]:

正确行为：
- 返回每个长度为 window 的连续窗口的平均值，结果长度为 len(nums) - window + 1；
- window <= 0 时抛出 ValueError；
- window > len(nums) 时返回空列表；
- 约束：len(nums) 最大 2 * 10^5，window 最大 1000，需在 2 秒内完成。

示例：
moving_average([1, 2, 3, 4], 2) -> [1.5, 2.5, 3.5]
moving_average([10], 1) -> [10.0]
moving_average([1, 2], 5) -> []''' + FIX_HINT,
    buggy_code=r'''def moving_average(nums: list[float], window: int) -> list[float]:
    if window <= 0:
        raise ValueError("window must be positive")
    result = []
    for i in range(len(nums) - window):
        result.append(sum(nums[i:i + window]) / window)
    return result
''',
    reference_solution=r'''def moving_average(nums: list[float], window: int) -> list[float]:
    if window <= 0:
        raise ValueError("window must be positive")
    n = len(nums)
    if window > n:
        return []
    result = []
    current = sum(nums[:window])
    result.append(current / window)
    for i in range(window, n):
        current += nums[i] - nums[i - window]
        result.append(current / window)
    return result
''',
    test_code=r'''def run_basic_tests(func):
    assert func([1, 2, 3, 4], 2) == [1.5, 2.5, 3.5]
    assert func([10], 1) == [10.0]
    assert func([1, 2, 3], 3) == [2.0]


def run_edge_tests(func):
    assert func([], 1) == []
    assert func([1, 2], 5) == []
    for bad in (0, -2):
        try:
            func([1, 2, 3], bad)
        except ValueError:
            pass
        else:
            raise AssertionError("window <= 0 应抛出 ValueError")


def run_perf_test(func):
    nums = list(range(200000))
    res = func(nums, 100)
    assert len(res) == 200000 - 100 + 1
    assert res[0] == 49.5
''',
)

# ---------------------------------------------------------------- BUG_02
add(
    id="BUG_02", difficulty="Easy", title="二分查找最左位置", entry_point="binary_search_left",
    prompt=r'''下面的函数用于在升序数组中查找目标值，但存在缺陷。正确的函数签名为：

def binary_search_left(arr: list[int], target: int) -> int:

正确行为：arr 为升序数组（可能含重复元素）。返回 target 第一次（最靠左）出现的下标；不存在则返回 -1。
空数组返回 -1。要求时间复杂度 O(log n)，数组长度最大 10^6。

示例：
binary_search_left([1, 2, 2, 2, 3], 2) -> 1
binary_search_left([1, 3, 5], 4) -> -1
binary_search_left([], 1) -> -1''' + FIX_HINT,
    buggy_code=r'''def binary_search_left(arr: list[int], target: int) -> int:
    lo, hi = 0, len(arr) - 1
    while lo <= hi:
        mid = (lo + hi) // 2
        if arr[mid] == target:
            return mid
        if arr[mid] < target:
            lo = mid + 1
        else:
            hi = mid - 1
    return -1
''',
    reference_solution=r'''def binary_search_left(arr: list[int], target: int) -> int:
    lo, hi = 0, len(arr)
    while lo < hi:
        mid = (lo + hi) // 2
        if arr[mid] < target:
            lo = mid + 1
        else:
            hi = mid
    if lo < len(arr) and arr[lo] == target:
        return lo
    return -1
''',
    test_code=r'''def run_basic_tests(func):
    assert func([1, 2, 2, 2, 3], 2) == 1
    assert func([1, 3, 5], 3) == 1
    assert func([1, 3, 5], 4) == -1


def run_edge_tests(func):
    assert func([], 1) == -1
    assert func([2, 2, 2, 2], 2) == 0
    assert func([1], 1) == 0
    assert func([1, 2, 3], 9) == -1


def run_perf_test(func):
    arr = [i // 3 for i in range(1000000)]
    assert func(arr, 500) == 1500
    for t in range(0, 20000):
        assert func(arr, t) == t * 3
''',
)

# ---------------------------------------------------------------- BUG_03
add(
    id="BUG_03", difficulty="Easy", title="分数归一化除零", entry_point="normalize_scores",
    prompt=r'''下面的函数用于把一组分数做 min-max 归一化，但存在缺陷。正确的函数签名为：

def normalize_scores(scores: list[float]) -> list[float]:

正确行为：
- 每个分数映射为 (x - min) / (max - min)，结果落在 [0.0, 1.0]；
- 空列表返回空列表；
- 所有分数相等（max == min）时，返回与输入等长、全为 0.0 的列表；
- 不得修改输入列表。约束：长度最大 5 * 10^5，需在 2 秒内完成。

示例：
normalize_scores([0, 5, 10]) -> [0.0, 0.5, 1.0]
normalize_scores([3, 3, 3]) -> [0.0, 0.0, 0.0]
normalize_scores([]) -> []''' + FIX_HINT,
    buggy_code=r'''def normalize_scores(scores: list[float]) -> list[float]:
    lo, hi = min(scores), max(scores)
    return [(s - lo) / (hi - lo) for s in scores]
''',
    reference_solution=r'''def normalize_scores(scores: list[float]) -> list[float]:
    if not scores:
        return []
    lo, hi = min(scores), max(scores)
    if hi == lo:
        return [0.0] * len(scores)
    span = hi - lo
    return [(s - lo) / span for s in scores]
''',
    test_code=r'''def run_basic_tests(func):
    assert func([0, 5, 10]) == [0.0, 0.5, 1.0]
    assert func([2, 4]) == [0.0, 1.0]
    assert func([-1, 0, 1]) == [0.0, 0.5, 1.0]


def run_edge_tests(func):
    assert func([]) == []
    assert func([3, 3, 3]) == [0.0, 0.0, 0.0]
    assert func([7]) == [0.0]
    data = [3, 1, 2]
    func(data)
    assert data == [3, 1, 2]


def run_perf_test(func):
    data = [float(i % 1000) for i in range(500000)]
    res = func(data)
    assert len(res) == 500000 and res[0] == 0.0 and res[999] == 1.0
''',
)

# ---------------------------------------------------------------- BUG_04
add(
    id="BUG_04", difficulty="Medium", title="按长度分组状态污染", entry_point="group_by_length",
    prompt=r'''下面的函数用于把单词按长度分组，但存在缺陷（多次调用结果会互相影响）。正确的函数签名为：

def group_by_length(words: list[str]) -> dict[int, list[str]]:

正确行为：返回字典，键为单词长度，值为该长度的所有单词，单词在组内保持输入中的先后顺序（重复单词都保留）。
每次调用相互独立，互不影响。空列表返回空字典。约束：words 最多 2 * 10^5 个，需在 2 秒内完成。

示例：
group_by_length(["a", "bb", "c"]) -> {1: ["a", "c"], 2: ["bb"]}
group_by_length(["xyz"]) -> {3: ["xyz"]}
group_by_length([]) -> {}''' + FIX_HINT,
    buggy_code=r'''def group_by_length(words: list[str], groups: dict[int, list[str]] = {}) -> dict[int, list[str]]:
    for w in words:
        groups.setdefault(len(w), []).append(w)
    return groups
''',
    reference_solution=r'''def group_by_length(words: list[str]) -> dict[int, list[str]]:
    groups: dict[int, list[str]] = {}
    for w in words:
        groups.setdefault(len(w), []).append(w)
    return groups
''',
    test_code=r'''def run_basic_tests(func):
    assert func(["a", "bb", "c"]) == {1: ["a", "c"], 2: ["bb"]}
    assert func(["xyz"]) == {3: ["xyz"]}
    assert func(["hi", "yo", "a"]) == {2: ["hi", "yo"], 1: ["a"]}


def run_edge_tests(func):
    assert func([]) == {}
    assert func(["", "", ""]) == {0: ["", "", ""]}
    assert func(["aa", "aa"]) == {2: ["aa", "aa"]}


def run_perf_test(func):
    words = ["w" * (i % 20 + 1) for i in range(200000)]
    res = func(words)
    assert sum(len(v) for v in res.values()) == 200000
''',
)

# ---------------------------------------------------------------- BUG_05
add(
    id="BUG_05", difficulty="Medium", title="区间合并终点错误", entry_point="merge_intervals",
    prompt=r'''下面的函数用于合并重叠区间，但存在缺陷。正确的函数签名为：

def merge_intervals(intervals: list[list[int]]) -> list[list[int]]:

正确行为：
- intervals 中每个元素为 [start, end]（start <= end），输入可能乱序；
- 若两个区间有重叠或端点相接（如 [1,2] 与 [2,3]），则合并为一个；
- 返回按起点升序排列的合并结果，每个结果区间是新建的列表；
- 不得修改输入；空输入返回空列表。
约束：区间数最大 2 * 10^5，需在 2 秒内完成。

示例：
merge_intervals([[1, 3], [2, 6], [8, 10], [15, 18]]) -> [[1, 6], [8, 10], [15, 18]]
merge_intervals([[1, 4], [4, 5]]) -> [[1, 5]]
merge_intervals([[1, 10], [2, 3]]) -> [[1, 10]]''' + FIX_HINT,
    buggy_code=r'''def merge_intervals(intervals: list[list[int]]) -> list[list[int]]:
    merged = []
    for start, end in sorted(intervals):
        if merged and start <= merged[-1][1]:
            merged[-1][1] = end
        else:
            merged.append([start, end])
    return merged
''',
    reference_solution=r'''def merge_intervals(intervals: list[list[int]]) -> list[list[int]]:
    merged: list[list[int]] = []
    for start, end in sorted(intervals):
        if merged and start <= merged[-1][1]:
            if end > merged[-1][1]:
                merged[-1][1] = end
        else:
            merged.append([start, end])
    return merged
''',
    test_code=r'''def run_basic_tests(func):
    assert func([[1, 3], [2, 6], [8, 10], [15, 18]]) == [[1, 6], [8, 10], [15, 18]]
    assert func([[1, 4], [4, 5]]) == [[1, 5]]
    assert func([[1, 10], [2, 3], [4, 5]]) == [[1, 10]]


def run_edge_tests(func):
    assert func([]) == []
    assert func([[5, 5]]) == [[5, 5]]
    data = [[8, 9], [1, 2], [2, 4]]
    assert func(data) == [[1, 4], [8, 9]]
    assert data == [[8, 9], [1, 2], [2, 4]]


def run_perf_test(func):
    data = [[i * 2, i * 2 + 3] for i in range(200000)]
    res = func(data)
    assert res == [[0, 400001]]
''',
)

# ---------------------------------------------------------------- BUG_06
add(
    id="BUG_06", difficulty="Medium", title="分页总页数错误", entry_point="paginate",
    prompt=r'''下面的函数用于列表分页，但存在缺陷。正确的函数签名为：

def paginate(items: list, page: int, page_size: int) -> dict:

正确行为：
- page 从 1 开始计数；page < 1 或 page_size < 1 时抛出 ValueError；
- 返回字典，包含三个键：
  "items"：当前页的元素列表（页码超出范围时为空列表）；
  "total_pages"：总页数，即 ceil(len(items) / page_size)，空列表为 0；
  "has_next"：当前页之后是否还有下一页（bool）。
- 约束：items 最多 10^6 个，需在 2 秒内完成。

示例：
paginate(list(range(10)), 1, 3) -> {"items": [0, 1, 2], "total_pages": 4, "has_next": True}
paginate(list(range(10)), 4, 3) -> {"items": [9], "total_pages": 4, "has_next": False}
paginate([], 1, 5) -> {"items": [], "total_pages": 0, "has_next": False}''' + FIX_HINT,
    buggy_code=r'''def paginate(items: list, page: int, page_size: int) -> dict:
    if page < 1 or page_size < 1:
        raise ValueError("invalid page arguments")
    total_pages = len(items) // page_size
    start = (page - 1) * page_size
    return {
        "items": items[start:start + page_size],
        "total_pages": total_pages,
        "has_next": page < total_pages,
    }
''',
    reference_solution=r'''def paginate(items: list, page: int, page_size: int) -> dict:
    if page < 1 or page_size < 1:
        raise ValueError("invalid page arguments")
    total_pages = (len(items) + page_size - 1) // page_size
    start = (page - 1) * page_size
    return {
        "items": items[start:start + page_size],
        "total_pages": total_pages,
        "has_next": page < total_pages,
    }
''',
    test_code=r'''def run_basic_tests(func):
    assert func(list(range(10)), 1, 3) == {"items": [0, 1, 2], "total_pages": 4, "has_next": True}
    assert func(list(range(10)), 4, 3) == {"items": [9], "total_pages": 4, "has_next": False}
    assert func(list(range(6)), 2, 3) == {"items": [3, 4, 5], "total_pages": 2, "has_next": False}


def run_edge_tests(func):
    assert func([], 1, 5) == {"items": [], "total_pages": 0, "has_next": False}
    assert func(list(range(5)), 9, 2) == {"items": [], "total_pages": 3, "has_next": False}
    for args in (([1], 0, 1), ([1], 1, 0), ([1], -1, 5)):
        try:
            func(*args)
        except ValueError:
            pass
        else:
            raise AssertionError("非法参数应抛出 ValueError")


def run_perf_test(func):
    items = list(range(1000000))
    for p in range(1, 10001):
        res = func(items, p, 100)
        assert len(res["items"]) == 100
    assert func(items, 10000, 100)["has_next"] is False
''',
)

# ---------------------------------------------------------------- BUG_07
add(
    id="BUG_07", difficulty="Medium", title="时长字符串解析", entry_point="parse_duration",
    prompt=r'''下面的函数用于把时长字符串解析为总秒数，但存在缺陷。正确的函数签名为：

def parse_duration(text: str) -> int:

正确行为：
- 字符串由一个或多个 "<非负整数><单位>" 片段紧挨着拼接而成，单位只能是小写的 d（天=86400 秒）、h（时=3600 秒）、m（分=60 秒）、s（秒=1 秒）；
- 片段顺序不限，同一单位可重复出现，结果为各片段秒数之和；
- 只要字符串中含有任何不符合上述格式的内容（空串、缺少单位、小数、空格、大写单位、未知字符等），一律抛出 ValueError。
- 约束：字符串长度最大 10^5，需在 2 秒内完成。

示例：
parse_duration("1h30m15s") -> 5415
parse_duration("2d") -> 172800
parse_duration("1h30") -> 抛出 ValueError
parse_duration("") -> 抛出 ValueError''' + FIX_HINT,
    buggy_code=r'''import re

UNITS = {"d": 86400, "h": 3600, "m": 60, "s": 1}


def parse_duration(text: str) -> int:
    total = 0
    for value, unit in re.findall(r"(\d+)([dhms])", text):
        total += int(value) * UNITS[unit]
    return total
''',
    reference_solution=r'''import re

UNITS = {"d": 86400, "h": 3600, "m": 60, "s": 1}
_FULL = re.compile(r"(?:[0-9]+[dhms])+")
_PART = re.compile(r"([0-9]+)([dhms])")


def parse_duration(text: str) -> int:
    if not isinstance(text, str) or not _FULL.fullmatch(text):
        raise ValueError(f"无法解析的时长: {text!r}")
    return sum(int(v) * UNITS[u] for v, u in _PART.findall(text))
''',
    test_code=r'''def _raises(func, arg):
    try:
        func(arg)
    except ValueError:
        return True
    return False


def run_basic_tests(func):
    assert func("1h30m15s") == 5415
    assert func("2d") == 172800
    assert func("1d1h1m1s") == 90061


def run_edge_tests(func):
    assert func("0s") == 0
    assert _raises(func, "")
    assert _raises(func, "1h30")
    assert _raises(func, "abc")
    assert _raises(func, "1.5h")
    assert _raises(func, "1h 30m")
    assert _raises(func, "5H")


def run_perf_test(func):
    text = "1h30m" * 20000
    assert func(text) == 20000 * 5400
''',
)

# ---------------------------------------------------------------- BUG_08
add(
    id="BUG_08", difficulty="Hard", title="最短路径距离计算", entry_point="shortest_distances",
    prompt=r'''下面的函数用于计算单源最短路径，但存在缺陷。正确的函数签名为：

def shortest_distances(n: int, edges: list[tuple[int, int, int]], src: int) -> list[int]:

正确行为：
- 图有 n 个节点（编号 0 ~ n-1），edges 中每个 (u, v, w) 表示一条从 u 到 v 的有向边，权重 w 为非负整数；可能有重复边、自环；
- 返回长度为 n 的列表，第 i 项是从 src 到 i 的最短距离；不可达的节点用 -1 表示（必须是整数 -1）；
- 约束：n 最大 5 * 10^4，边数最大 2 * 10^5，需在 2 秒内完成。

示例：
shortest_distances(4, [(0, 1, 1), (1, 2, 2), (0, 2, 5), (2, 3, 1)], 0) -> [0, 1, 3, 4]
shortest_distances(3, [(0, 1, 4)], 0) -> [0, 4, -1]
shortest_distances(2, [(0, 1, 5), (0, 1, 2)], 0) -> [0, 2]''' + FIX_HINT,
    buggy_code=r'''import heapq


def shortest_distances(n: int, edges: list[tuple[int, int, int]], src: int) -> list[int]:
    adj = [[] for _ in range(n)]
    for u, v, w in edges:
        adj[u].append((v, w))
    dist = [float("inf")] * n
    dist[src] = 0
    seen = {src}
    heap = [(0, src)]
    while heap:
        d, u = heapq.heappop(heap)
        for v, w in adj[u]:
            if v not in seen:
                seen.add(v)
                dist[v] = d + w
                heapq.heappush(heap, (d + w, v))
    return dist
''',
    reference_solution=r'''import heapq


def shortest_distances(n: int, edges: list[tuple[int, int, int]], src: int) -> list[int]:
    adj = [[] for _ in range(n)]
    for u, v, w in edges:
        adj[u].append((v, w))
    INF = float("inf")
    dist = [INF] * n
    dist[src] = 0
    heap = [(0, src)]
    while heap:
        d, u = heapq.heappop(heap)
        if d > dist[u]:
            continue
        for v, w in adj[u]:
            nd = d + w
            if nd < dist[v]:
                dist[v] = nd
                heapq.heappush(heap, (nd, v))
    return [-1 if d == INF else d for d in dist]
''',
    test_code=r'''def run_basic_tests(func):
    assert func(4, [(0, 1, 1), (1, 2, 2), (0, 2, 5), (2, 3, 1)], 0) == [0, 1, 3, 4]
    assert func(3, [(0, 1, 4)], 0) == [0, 4, -1]
    assert func(2, [(0, 1, 5), (0, 1, 2)], 0) == [0, 2]


def run_edge_tests(func):
    assert func(1, [], 0) == [0]
    assert func(3, [], 1) == [-1, 0, -1]
    assert func(3, [(0, 1, 0), (1, 2, 0), (2, 2, 7)], 0) == [0, 0, 0]
    res = func(3, [(0, 1, 1)], 2)
    assert res == [-1, -1, 0] and all(isinstance(x, int) for x in res)


def run_perf_test(func):
    import random
    rng = random.Random(2024)
    n = 30000
    edges = [(i, i + 1, rng.randint(1, 10)) for i in range(n - 1)]
    for _ in range(100000):
        edges.append((rng.randrange(n), rng.randrange(n), rng.randint(1, 100)))
    res = func(n, edges, 0)
    assert res[0] == 0 and len(res) == n
    assert all(x >= 0 for x in res)
''',
)

# ---------------------------------------------------------------- BUG_09
add(
    id="BUG_09", difficulty="Hard", title="带过期的LRU缓存", entry_point="simulate_ttl_lru",
    prompt=r'''下面的函数用于模拟"带过期时间的 LRU 缓存"，但存在缺陷。正确的函数签名为：

def simulate_ttl_lru(capacity: int, ttl: int, ops: list[tuple]) -> list[int]:

正确行为：ops 按顺序执行，时间 now 单调不减。两种操作：
- ("put", key, value, now)：写入或覆盖 key。无论是新写入还是覆盖，都要把写入时间记为 now，并把该 key 视为"最近使用"。若写入后条目数超过 capacity，淘汰"最久未使用"的条目。capacity <= 0 时，put 不做任何事。
- ("get", key, now)：若 key 不存在，结果为 -1；若 key 存在但已过期（now - 写入时间 >= ttl，即恰好满 ttl 也算过期），则删除该条目，结果为 -1；否则结果为其值，并把该 key 视为"最近使用"（不更新写入时间）。
- 返回所有 get 操作的结果，按顺序组成列表（put 不产生结果）。key、value 均为整数或字符串，value 为整数。
- 约束：ops 最多 2 * 10^5 个，需在 2 秒内完成。

示例：
simulate_ttl_lru(2, 10, [("put","a",1,0), ("put","b",2,1), ("get","a",2), ("put","c",3,3), ("get","b",4), ("get","a",5)]) -> [1, -1, 1]
simulate_ttl_lru(5, 5, [("put","a",1,0), ("get","a",4), ("get","a",5)]) -> [1, -1]''' + FIX_HINT,
    buggy_code=r'''from collections import OrderedDict


def simulate_ttl_lru(capacity: int, ttl: int, ops: list[tuple]) -> list[int]:
    cache = OrderedDict()
    results = []
    for op in ops:
        if op[0] == "put":
            _, key, value, now = op
            if capacity <= 0:
                continue
            if key in cache:
                cache[key] = (value, now)
            else:
                cache[key] = (value, now)
                if len(cache) > capacity:
                    cache.popitem(last=False)
        else:
            _, key, now = op
            item = cache.get(key)
            if item is None:
                results.append(-1)
                continue
            value, stored = item
            if now - stored > ttl:
                del cache[key]
                results.append(-1)
            else:
                cache.move_to_end(key)
                results.append(value)
    return results
''',
    reference_solution=r'''from collections import OrderedDict


def simulate_ttl_lru(capacity: int, ttl: int, ops: list[tuple]) -> list[int]:
    cache: OrderedDict = OrderedDict()
    results: list[int] = []
    for op in ops:
        if op[0] == "put":
            _, key, value, now = op
            if capacity <= 0:
                continue
            cache[key] = (value, now)
            cache.move_to_end(key)
            if len(cache) > capacity:
                cache.popitem(last=False)
        else:
            _, key, now = op
            item = cache.get(key)
            if item is None:
                results.append(-1)
                continue
            value, stored = item
            if now - stored >= ttl:
                del cache[key]
                results.append(-1)
            else:
                cache.move_to_end(key)
                results.append(value)
    return results
''',
    test_code=r'''def run_basic_tests(func):
    ops = [("put", "a", 1, 0), ("put", "b", 2, 1), ("get", "a", 2),
           ("put", "c", 3, 3), ("get", "b", 4), ("get", "a", 5)]
    assert func(2, 10, ops) == [1, -1, 1]
    assert func(5, 5, [("put", "a", 1, 0), ("get", "a", 4), ("get", "a", 5)]) == [1, -1]
    ops2 = [("put", "a", 1, 0), ("put", "b", 2, 1), ("put", "a", 10, 2),
            ("put", "c", 3, 3), ("get", "a", 4), ("get", "b", 5)]
    assert func(2, 100, ops2) == [10, -1]


def run_edge_tests(func):
    assert func(0, 10, [("put", "a", 1, 0), ("get", "a", 1)]) == [-1]
    assert func(3, 10, []) == []
    assert func(2, 5, [("put", "a", 1, 0), ("put", "a", 2, 4), ("get", "a", 8)]) == [2]
    assert func(1, 100, [("put", "a", 1, 0), ("put", "b", 2, 1), ("get", "a", 2), ("get", "b", 3)]) == [-1, 2]


def run_perf_test(func):
    ops = []
    for i in range(200000):
        if i % 2 == 0:
            ops.append(("put", i % 3000, i, i))
        else:
            ops.append(("get", (i * 7) % 3000, i))
    res = func(1000, 50000, ops)
    assert len(res) == 100000
''',
)

# ---------------------------------------------------------------- BUG_10
add(
    id="BUG_10", difficulty="Hard", title="字典序最小拓扑排序", entry_point="lexi_topo_order",
    prompt=r'''下面的函数用于求"字典序最小的拓扑排序"，但存在缺陷。正确的函数签名为：

def lexi_topo_order(n: int, edges: list[tuple[int, int]]) -> list[int]:

正确行为：
- 图有 n 个节点（编号 0 ~ n-1），edges 中每个 (u, v) 表示 u 必须排在 v 之前，可能有重复边；
- 返回一个包含全部 n 个节点的拓扑序，并且在所有合法拓扑序中字典序最小（即每一步都在当前可选节点中取编号最小的）；
- 如果图中存在环（含自环），无法排出全部节点，则返回空列表 []；n == 0 时也返回 []；
- 约束：n 最大 10^5，边数最大 2 * 10^5，需在 2 秒内完成。

示例：
lexi_topo_order(4, [(2, 1), (3, 0)]) -> [2, 1, 3, 0]
lexi_topo_order(3, []) -> [0, 1, 2]
lexi_topo_order(3, [(0, 1), (1, 2), (2, 0)]) -> []''' + FIX_HINT,
    buggy_code=r'''from collections import deque


def lexi_topo_order(n: int, edges: list[tuple[int, int]]) -> list[int]:
    adj = [[] for _ in range(n)]
    indeg = [0] * n
    for u, v in edges:
        adj[u].append(v)
        indeg[v] += 1
    queue = deque(i for i in range(n) if indeg[i] == 0)
    order = []
    while queue:
        u = queue.popleft()
        order.append(u)
        for v in adj[u]:
            indeg[v] -= 1
            if indeg[v] == 0:
                queue.append(v)
    return order
''',
    reference_solution=r'''import heapq


def lexi_topo_order(n: int, edges: list[tuple[int, int]]) -> list[int]:
    if n == 0:
        return []
    adj = [[] for _ in range(n)]
    indeg = [0] * n
    for u, v in edges:
        adj[u].append(v)
        indeg[v] += 1
    heap = [i for i in range(n) if indeg[i] == 0]
    heapq.heapify(heap)
    order: list[int] = []
    while heap:
        u = heapq.heappop(heap)
        order.append(u)
        for v in adj[u]:
            indeg[v] -= 1
            if indeg[v] == 0:
                heapq.heappush(heap, v)
    return order if len(order) == n else []
''',
    test_code=r'''def run_basic_tests(func):
    assert func(4, [(2, 1), (3, 0)]) == [2, 1, 3, 0]
    assert func(3, []) == [0, 1, 2]
    assert func(3, [(0, 1), (0, 2), (1, 2)]) == [0, 1, 2]


def run_edge_tests(func):
    assert func(0, []) == []
    assert func(3, [(0, 1), (1, 2), (2, 0)]) == []
    assert func(1, [(0, 0)]) == []
    assert func(3, [(0, 1), (1, 0)]) == []
    assert func(2, [(0, 1), (0, 1)]) == [0, 1]


def run_perf_test(func):
    import random
    rng = random.Random(99)
    n = 100000
    edges = []
    for _ in range(200000):
        a, b = rng.randrange(n), rng.randrange(n)
        if a != b:
            edges.append((min(a, b), max(a, b)))
    res = func(n, edges)
    assert len(res) == n
    pos = {v: i for i, v in enumerate(res)}
    assert all(pos[u] < pos[v] for u, v in edges[:5000])
''',
)

# -*- coding: utf-8 -*-
"""算法类题目（ALG_01 ~ ALG_10）。所有代码字段均为原始字符串，由 build_dataset.py 统一校验并导出。"""

PROBLEMS = []


def add(**kw):
    kw.setdefault("category", "Algorithm")
    kw.setdefault("buggy_code", "")
    PROBLEMS.append(kw)


# ---------------------------------------------------------------- ALG_01
add(
    id="ALG_01", difficulty="Easy", title="区间合并与空闲统计", entry_point="calc_idle_time",
    prompt=r'''请实现函数：

def calc_idle_time(intervals: list[tuple[int, int]], total_end: int) -> int:

背景：时间轴为 [0, total_end]。每个任务占用半开区间 [start, end)，区间可能重叠、乱序，也可能超出时间轴范围。
要求返回时间轴 [0, total_end] 内没有被任何任务占用的总时长（整数）。

规则与约束：
1. 先把每个区间裁剪到 [0, total_end] 内，再统计被覆盖的长度（重叠部分只算一次）。
2. start >= end 的区间视为空区间，直接忽略。
3. 若 total_end <= 0，返回 0。
4. 区间数量最多 10^5，坐标为 int，且需在 2 秒内完成。

示例：
calc_idle_time([(1, 3), (2, 5)], 10) -> 6
calc_idle_time([(0, 4), (6, 8)], 10) -> 4
calc_idle_time([(-3, 2), (8, 20)], 10) -> 6
calc_idle_time([], 0) -> 0''',
    reference_solution=r'''def calc_idle_time(intervals: list[tuple[int, int]], total_end: int) -> int:
    if total_end <= 0:
        return 0
    clipped = []
    for s, e in intervals:
        s = max(s, 0)
        e = min(e, total_end)
        if s < e:
            clipped.append((s, e))
    clipped.sort()
    covered = 0
    cur_s = cur_e = None
    for s, e in clipped:
        if cur_e is None or s > cur_e:
            if cur_e is not None:
                covered += cur_e - cur_s
            cur_s, cur_e = s, e
        else:
            cur_e = max(cur_e, e)
    if cur_e is not None:
        covered += cur_e - cur_s
    return total_end - covered
''',
    test_code=r'''def run_basic_tests(func):
    assert func([(1, 3), (2, 5)], 10) == 6
    assert func([(0, 4), (6, 8)], 10) == 4
    assert func([(-3, 2), (8, 20)], 10) == 6


def run_edge_tests(func):
    assert func([], 0) == 0
    assert func([], 7) == 7
    assert func([(5, 5), (9, 3)], 10) == 10
    assert func([(0, 10)], 10) == 0
    assert func([(0, 5)], -5) == 0


def run_perf_test(func):
    data = [(i, i + 2) for i in range(0, 300000, 3)]
    assert func(data, 400000) == 200000
''',
)

# ---------------------------------------------------------------- ALG_02
add(
    id="ALG_02", difficulty="Easy", title="和为目标的数对计数", entry_point="count_pairs_with_sum",
    prompt=r'''请实现函数：

def count_pairs_with_sum(nums: list[int], target: int) -> int:

要求统计"不同取值的数对"个数：数对 (a, b) 满足 a <= b 且 a + b == target，且 a、b 都在 nums 中出现。
- 当 a == b 时，要求该值在 nums 中至少出现 2 次才算一对；
- 取值相同的数对只算一次，与出现次数、下标无关。

约束：len(nums) <= 4 * 10^5，元素可为负数，需在 2 秒内完成。

示例：
count_pairs_with_sum([1, 5, 3, 3, 3, 2, 4], 6) -> 3   # (1,5) (3,3) (2,4)
count_pairs_with_sum([1, 1, 1], 2) -> 1
count_pairs_with_sum([], 5) -> 0''',
    reference_solution=r'''from collections import Counter


def count_pairs_with_sum(nums: list[int], target: int) -> int:
    cnt = Counter(nums)
    total = 0
    for a, c in cnt.items():
        b = target - a
        if a < b and b in cnt:
            total += 1
        elif a == b and c >= 2:
            total += 1
    return total
''',
    test_code=r'''def run_basic_tests(func):
    assert func([1, 5, 3, 3, 3, 2, 4], 6) == 3
    assert func([1, 1, 1], 2) == 1
    assert func([4, 4, 4, 2, 2], 6) == 1


def run_edge_tests(func):
    assert func([], 5) == 0
    assert func([3], 6) == 0
    assert func([-1, 1, 0, 0], 0) == 2
    assert func([2, 2], 5) == 0


def run_perf_test(func):
    nums = list(range(-200000, 200000))
    assert func(nums, 0) == 199999
''',
)

# ---------------------------------------------------------------- ALG_03
add(
    id="ALG_03", difficulty="Easy", title="最长无重复子串窗口", entry_point="longest_unique_window",
    prompt=r'''请实现函数：

def longest_unique_window(s: str) -> tuple[int, int]:

在字符串 s 中找出"不含重复字符"的最长连续子串，返回 (长度, 起始下标)。
若有多个长度相同的最长子串，返回起始下标最小（最靠左）的那个。空串返回 (0, 0)。
区分大小写，按 Unicode 字符计算。len(s) 最大约 2 * 10^5，需在 2 秒内完成。

示例：
longest_unique_window("abcabcbb") -> (3, 0)
longest_unique_window("pwwkew") -> (3, 2)
longest_unique_window("abba") -> (2, 0)
longest_unique_window("") -> (0, 0)''',
    reference_solution=r'''def longest_unique_window(s: str) -> tuple[int, int]:
    last: dict[str, int] = {}
    left = 0
    best_len, best_start = 0, 0
    for right, ch in enumerate(s):
        if ch in last and last[ch] >= left:
            left = last[ch] + 1
        last[ch] = right
        length = right - left + 1
        if length > best_len:
            best_len, best_start = length, left
    return (best_len, best_start)
''',
    test_code=r'''def run_basic_tests(func):
    assert func("abcabcbb") == (3, 0)
    assert func("bbbbb") == (1, 0)
    assert func("pwwkew") == (3, 2)


def run_edge_tests(func):
    assert func("") == (0, 0)
    assert func("a") == (1, 0)
    assert func("abba") == (2, 0)
    assert func("中文中") == (2, 0)


def run_perf_test(func):
    s = "".join(chr(97 + i % 26) for i in range(200000))
    assert func(s) == (26, 0)
''',
)

# ---------------------------------------------------------------- ALG_04
add(
    id="ALG_04", difficulty="Medium", title="高频词前K名", entry_point="top_k_frequent",
    prompt=r'''请实现函数：

def top_k_frequent(words: list[str], k: int) -> list[str]:

返回出现次数最多的前 k 个不同单词。排序规则：
1. 出现次数多的在前；
2. 次数相同时，按字典序（Python 默认字符串比较）从小到大。
若 k 大于不同单词的个数，返回全部；若 k <= 0，返回空列表。
len(words) 最大 2 * 10^5，需在 2 秒内完成。

示例：
top_k_frequent(["i", "love", "leetcode", "i", "love", "coding"], 2) -> ["i", "love"]
top_k_frequent(["the","day","is","sunny","the","the","the","sunny","is","is"], 4) -> ["the", "is", "sunny", "day"]
top_k_frequent(["b", "a", "c"], 2) -> ["a", "b"]''',
    reference_solution=r'''from collections import Counter


def top_k_frequent(words: list[str], k: int) -> list[str]:
    if k <= 0:
        return []
    cnt = Counter(words)
    ordered = sorted(cnt.items(), key=lambda kv: (-kv[1], kv[0]))
    return [w for w, _ in ordered[:k]]
''',
    test_code=r'''def run_basic_tests(func):
    assert func(["i", "love", "leetcode", "i", "love", "coding"], 2) == ["i", "love"]
    assert func(["the", "day", "is", "sunny", "the", "the", "the", "sunny", "is", "is"], 4) == ["the", "is", "sunny", "day"]
    assert func(["b", "a", "c"], 2) == ["a", "b"]


def run_edge_tests(func):
    assert func([], 3) == []
    assert func(["a"], 0) == []
    assert func(["a", "b"], 10) == ["a", "b"]
    assert func(["a", "a"], -1) == []


def run_perf_test(func):
    words = [f"w{i % 5000}" for i in range(200000)]
    assert func(words, 3) == ["w0", "w1", "w10"]
''',
)

# ---------------------------------------------------------------- ALG_05
add(
    id="ALG_05", difficulty="Medium", title="最少会议室数量", entry_point="min_rooms",
    prompt=r'''请实现函数：

def min_rooms(meetings: list[tuple[int, int]]) -> int:

每个会议占用半开区间 [start, end)，即一个会议的结束时刻恰好等于另一个会议的开始时刻时，两者不冲突，可共用同一会议室。
返回安排所有会议所需的最少会议室数量。start >= end 的会议视为无效会议，直接忽略。没有有效会议时返回 0。
会议数量最大 10^5，需在 2 秒内完成。

示例：
min_rooms([(0, 30), (5, 10), (15, 20)]) -> 2
min_rooms([(7, 10), (2, 4)]) -> 1
min_rooms([(1, 5), (5, 8)]) -> 1''',
    reference_solution=r'''def min_rooms(meetings: list[tuple[int, int]]) -> int:
    valid = [(s, e) for s, e in meetings if s < e]
    starts = sorted(s for s, _ in valid)
    ends = sorted(e for _, e in valid)
    rooms = 0
    j = 0
    for s in starts:
        if ends[j] <= s:
            j += 1
        else:
            rooms += 1
    return rooms
''',
    test_code=r'''def run_basic_tests(func):
    assert func([(0, 30), (5, 10), (15, 20)]) == 2
    assert func([(7, 10), (2, 4)]) == 1
    assert func([(1, 5), (5, 8)]) == 1


def run_edge_tests(func):
    assert func([]) == 0
    assert func([(3, 3)]) == 0
    assert func([(1, 2), (1, 2), (1, 2)]) == 3
    assert func([(1, 4), (2, 5), (3, 6)]) == 3


def run_perf_test(func):
    meetings = [(i, i + 5) for i in range(100000)]
    assert func(meetings) == 5
''',
)

# ---------------------------------------------------------------- ALG_06
add(
    id="ALG_06", difficulty="Medium", title="可破一墙的最短路径", entry_point="shortest_path_grid",
    prompt=r'''请实现函数：

def shortest_path_grid(grid: list[str]) -> int:

grid 是由等长字符串组成的矩阵，字符含义：'S' 起点（恰好 1 个），'E' 终点（恰好 1 个），'.' 空地，'#' 墙。
每一步可向上、下、左、右移动到相邻格子，代价为 1。你最多可以"穿过"一堵墙：即整条路径中最多有一个格子是 '#'。
返回从 S 到 E 的最少步数；若无法到达，返回 -1。

约束：矩阵最大 300 x 300，需在 2 秒内完成。

示例：
shortest_path_grid(["S.#", "..#", "#.E"]) -> 4
shortest_path_grid(["S#E"]) -> 2
shortest_path_grid(["S##E"]) -> -1
shortest_path_grid(["SE"]) -> 1''',
    reference_solution=r'''from collections import deque


def shortest_path_grid(grid: list[str]) -> int:
    rows = len(grid)
    if rows == 0:
        return -1
    cols = len(grid[0])
    start = end = None
    for r in range(rows):
        for c in range(cols):
            if grid[r][c] == "S":
                start = (r, c)
            elif grid[r][c] == "E":
                end = (r, c)
    if start is None or end is None:
        return -1
    dist = [-1] * (rows * cols * 2)
    sidx = (start[0] * cols + start[1]) * 2
    dist[sidx] = 0
    queue = deque([(start[0], start[1], 0)])
    while queue:
        r, c, used = queue.popleft()
        d = dist[(r * cols + c) * 2 + used]
        if (r, c) == end:
            return d
        for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nr, nc = r + dr, c + dc
            if not (0 <= nr < rows and 0 <= nc < cols):
                continue
            nu = used + (1 if grid[nr][nc] == "#" else 0)
            if nu > 1:
                continue
            idx = (nr * cols + nc) * 2 + nu
            if dist[idx] == -1:
                dist[idx] = d + 1
                queue.append((nr, nc, nu))
    return -1
''',
    test_code=r'''def run_basic_tests(func):
    assert func(["S.#", "..#", "#.E"]) == 4
    assert func(["S#E"]) == 2
    assert func(["S#", "#E"]) == 2


def run_edge_tests(func):
    assert func(["SE"]) == 1
    assert func(["S##E"]) == -1
    assert func(["S.E"]) == 2
    assert func(["S#", "##", "#E"]) == -1


def run_perf_test(func):
    n = 300
    rows = []
    for r in range(n):
        row = ["."] * n
        row[150] = "#"
        rows.append(row)
    rows[0][0] = "S"
    rows[n - 1][n - 1] = "E"
    grid = ["".join(row) for row in rows]
    assert func(grid) == 2 * (n - 1)
''',
)

# ---------------------------------------------------------------- ALG_07
add(
    id="ALG_07", difficulty="Medium", title="硬币组合数取模", entry_point="coin_change_ways",
    prompt=r'''请实现函数：

def coin_change_ways(coins: list[int], amount: int) -> int:

给定若干种面值为正整数的硬币（每种数量无限），求凑出金额 amount 的"组合数"（不计顺序，如 1+2 与 2+1 视为同一种）。
结果对 1_000_000_007 取模后返回。
规则：
- amount == 0 时返回 1（什么都不选算一种）；
- amount < 0 时返回 0；
- coins 中若有重复面值，按同一种面值处理；
- 无法凑出时返回 0。
约束：amount 最大 10^5，coins 最多 30 种，需在 2 秒内完成。

示例：
coin_change_ways([1, 2, 5], 5) -> 4
coin_change_ways([2], 3) -> 0
coin_change_ways([10], 10) -> 1
coin_change_ways([], 0) -> 1''',
    reference_solution=r'''def coin_change_ways(coins: list[int], amount: int) -> int:
    MOD = 1_000_000_007
    if amount < 0:
        return 0
    dp = [0] * (amount + 1)
    dp[0] = 1
    for coin in set(coins):
        if coin <= 0:
            continue
        for v in range(coin, amount + 1):
            dp[v] = (dp[v] + dp[v - coin]) % MOD
    return dp[amount] % MOD
''',
    test_code=r'''def run_basic_tests(func):
    assert func([1, 2, 5], 5) == 4
    assert func([2], 3) == 0
    assert func([1, 2, 5], 11) == 11


def run_edge_tests(func):
    assert func([], 0) == 1
    assert func([], 5) == 0
    assert func([3, 5], -1) == 0
    assert func([1, 1, 1], 4) == 1


def run_perf_test(func):
    coins = [1, 2, 3, 5, 7, 10, 20, 25, 50, 100, 200, 500]
    r = func(coins, 100000)
    assert isinstance(r, int) and 0 <= r < 1_000_000_007
''',
)

# ---------------------------------------------------------------- ALG_08
add(
    id="ALG_08", difficulty="Hard", title="最长递增子序列计数", entry_point="count_lis",
    prompt=r'''请实现函数：

def count_lis(nums: list[int]) -> int:

求数组 nums 中"最长严格递增子序列"的个数。子序列按下标区分：取值相同但下标不同的子序列视为不同的子序列。
结果对 1_000_000_007 取模后返回。空数组返回 0。
约束：len(nums) 最大 5 * 10^4，元素为任意整数（可为负、可重复），需在 2 秒内完成（朴素 O(n^2) 会超时）。

示例：
count_lis([1, 3, 5, 4, 7]) -> 2      # 1,3,5,7 与 1,3,4,7
count_lis([2, 2, 2, 2, 2]) -> 5
count_lis([1, 2, 4, 3, 5, 4, 7, 2]) -> 3
count_lis([]) -> 0''',
    reference_solution=r'''def count_lis(nums: list[int]) -> int:
    MOD = 1_000_000_007
    n = len(nums)
    if n == 0:
        return 0
    vals = sorted(set(nums))
    rank = {v: i + 1 for i, v in enumerate(vals)}
    m = len(vals)
    tree_len = [0] * (m + 1)
    tree_cnt = [0] * (m + 1)

    def query(i: int) -> tuple[int, int]:
        best_l, best_c = 0, 0
        while i > 0:
            l, c = tree_len[i], tree_cnt[i]
            if l > best_l:
                best_l, best_c = l, c
            elif l == best_l:
                best_c += c
            i -= i & -i
        return best_l, best_c % MOD

    def update(i: int, l: int, c: int) -> None:
        while i <= m:
            if l > tree_len[i]:
                tree_len[i], tree_cnt[i] = l, c
            elif l == tree_len[i]:
                tree_cnt[i] = (tree_cnt[i] + c) % MOD
            i += i & -i

    best = 0
    total = 0
    for x in nums:
        r = rank[x]
        l, c = query(r - 1)
        if l == 0:
            c = 1
        l += 1
        update(r, l, c)
        if l > best:
            best, total = l, c
        elif l == best:
            total = (total + c) % MOD
    return total % MOD
''',
    test_code=r'''def run_basic_tests(func):
    assert func([1, 3, 5, 4, 7]) == 2
    assert func([2, 2, 2, 2, 2]) == 5
    assert func([1, 2, 4, 3, 5, 4, 7, 2]) == 3


def run_edge_tests(func):
    assert func([]) == 0
    assert func([7]) == 1
    assert func([5, 4, 3, 2, 1]) == 5
    assert func([-3, -1, -1, 0]) == 2


def run_perf_test(func):
    import random
    rng = random.Random(12345)
    nums = [rng.randint(-10**9, 10**9) for _ in range(20000)]
    r = func(nums)
    assert isinstance(r, int) and 0 <= r < 1_000_000_007
    assert func([5] * 20000) == 20000
''',
)

# ---------------------------------------------------------------- ALG_09
add(
    id="ALG_09", difficulty="Hard", title="滑动窗口中位数", entry_point="sliding_window_median",
    prompt=r'''请实现函数：

def sliding_window_median(nums: list[int], k: int) -> list[float]:

对长度为 k 的滑动窗口，依次返回每个窗口的中位数（浮点数）：
- 窗口大小 k 为奇数时，中位数是排序后正中间的数；
- k 为偶数时，是排序后中间两个数的平均值。
返回列表长度为 len(nums) - k + 1。
规则：k < 1 时抛出 ValueError；k > len(nums) 时返回空列表。
约束：len(nums) 最大 10^5，k 最大 1000，元素为 32 位整数，需在 2 秒内完成。

示例：
sliding_window_median([1, 3, -1, -3, 5, 3, 6, 7], 3) -> [1.0, -1.0, -1.0, 3.0, 5.0, 6.0]
sliding_window_median([1, 2, 3, 4], 2) -> [1.5, 2.5, 3.5]
sliding_window_median([5], 1) -> [5.0]''',
    reference_solution=r'''import bisect


def sliding_window_median(nums: list[int], k: int) -> list[float]:
    if k < 1:
        raise ValueError("k 必须 >= 1")
    n = len(nums)
    if k > n:
        return []
    window = sorted(nums[:k])
    half = k // 2
    odd = k % 2 == 1

    def median() -> float:
        if odd:
            return float(window[half])
        return (window[half - 1] + window[half]) / 2

    result = [median()]
    for i in range(k, n):
        del window[bisect.bisect_left(window, nums[i - k])]
        bisect.insort(window, nums[i])
        result.append(median())
    return result
''',
    test_code=r'''def run_basic_tests(func):
    assert func([1, 3, -1, -3, 5, 3, 6, 7], 3) == [1.0, -1.0, -1.0, 3.0, 5.0, 6.0]
    assert func([1, 2, 3, 4], 2) == [1.5, 2.5, 3.5]
    assert func([5], 1) == [5.0]


def run_edge_tests(func):
    assert func([], 1) == []
    assert func([1, 2], 3) == []
    assert func([2147483647, 2147483647], 2) == [2147483647.0]
    try:
        func([1, 2, 3], 0)
    except ValueError:
        pass
    else:
        raise AssertionError("k=0 应抛出 ValueError")


def run_perf_test(func):
    import random
    rng = random.Random(7)
    nums = [rng.randint(-2**31, 2**31 - 1) for _ in range(100000)]
    res = func(nums, 1000)
    assert len(res) == 100000 - 1000 + 1
''',
)

# ---------------------------------------------------------------- ALG_10
add(
    id="ALG_10", difficulty="Hard", title="最多K笔交易的最大利润", entry_point="max_profit_k",
    prompt=r'''请实现函数：

def max_profit_k(k: int, prices: list[int]) -> int:

prices[i] 是某股票第 i 天的价格。你最多可以完成 k 笔交易（一笔交易 = 一次买入 + 一次卖出），
且在再次买入之前必须先卖出手中的股票（同一时刻最多持有一股，同一天可以先卖后买）。
返回能获得的最大利润；无法盈利时返回 0。
规则：k <= 0 或 prices 少于 2 天时返回 0。
约束：len(prices) 最大 10^4，k 最大 10^4（k 很大时需要有高效的处理方式），需在 2 秒内完成。

示例：
max_profit_k(2, [3, 2, 6, 5, 0, 3]) -> 7
max_profit_k(2, [2, 4, 1]) -> 2
max_profit_k(1, [7, 6, 4, 3, 1]) -> 0
max_profit_k(3, [1, 5, 2, 8, 3, 9]) -> 16''',
    reference_solution=r'''def max_profit_k(k: int, prices: list[int]) -> int:
    n = len(prices)
    if k <= 0 or n < 2:
        return 0
    if k >= n // 2:
        return sum(max(0, prices[i] - prices[i - 1]) for i in range(1, n))
    buy = [-10**18] * (k + 1)
    sell = [0] * (k + 1)
    for p in prices:
        for j in range(1, k + 1):
            if sell[j - 1] - p > buy[j]:
                buy[j] = sell[j - 1] - p
            if buy[j] + p > sell[j]:
                sell[j] = buy[j] + p
    return sell[k]
''',
    test_code=r'''def run_basic_tests(func):
    assert func(2, [3, 2, 6, 5, 0, 3]) == 7
    assert func(2, [2, 4, 1]) == 2
    assert func(3, [1, 5, 2, 8, 3, 9]) == 16


def run_edge_tests(func):
    assert func(0, [1, 5]) == 0
    assert func(3, []) == 0
    assert func(100, [1, 2, 3, 4, 5]) == 4
    assert func(1, [7, 6, 4, 3, 1]) == 0


def run_perf_test(func):
    assert func(50, list(range(10000))) == 9999
    prices = [(i * 37) % 101 for i in range(10000)]
    r = func(50, prices)
    assert isinstance(r, int) and r > 0
''',
)

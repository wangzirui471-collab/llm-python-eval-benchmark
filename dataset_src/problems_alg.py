# -*- coding: utf-8 -*-
"""高难算法类题目（ALG_01 ~ ALG_10：4 Hard + 6 Extreme）。"""

# -*- coding: utf-8 -*-
"""第 1 轮前 5 道高难算法题（ALG_01 ~ ALG_05）。"""

PROBLEMS = []


def add(**kw):
    kw.setdefault("category", "Algorithm")
    kw.setdefault("buggy_code", "")
    PROBLEMS.append(kw)


# ============================================================================
# ALG_01 (Hard): 冷却与奇偶反转区间调度
# ============================================================================
add(
    id="ALG_01",
    difficulty="Hard",
    title="冷却与奇偶反转区间调度",
    entry_point="schedule_cooling_jobs",
    prompt=r'''请实现函数：

def schedule_cooling_jobs(jobs: list[tuple[int, int, int, int]]) -> int:

给定若干候选任务，每个任务为四元组 (start, end, weight, tag)，均为整数，其中 [start, end) 表示任务占用时间段，weight 为基础权重（可为正、零或负），tag 为任务标签。你需要从中选出一个有序任务子序列（允许选 0 个任务），使得总收益最大。

请严格遵守以下全部规约（注意反直觉规则）：
1. 非法过滤：若某任务满足 start >= end，直接忽略该任务。
2. 相邻衔接与动态冷却规则：
   设你选出的任务按执行先后顺序依次为 J_1, J_2, ..., J_k。对任意相邻的先执行任务 J_i=(s_i, e_i, w_i, t_i) 与紧随其后的任务 J_{i+1}=(s_{i+1}, e_{i+1}, w_{i+1}, t_{i+1})，必须满足：
   - 若 t_i 为偶数（t_i % 2 == 0）：执行完 J_i 后需经历等同于其自身时长的冷却期，即必须满足 s_{i+1} >= e_i + (e_i - s_i)；
   - 若 t_i 为奇数（t_i % 2 != 0）：允许下一个任务提前 1 个单位抢跑重叠，但必须严格晚于 J_i 开始，即必须满足 s_{i+1} >= max(s_i + 1, e_i - 1)。
   （注意：同一输入任务不可被重复选中；由于合法衔接始终满足 s_{i+1} >= s_i + 1，故选中序列的起始时间必然严格递增。）
3. 奇偶位反直觉计分规则：
   选出的任务按先后顺序从 1 开始编号（第 1 个、第 2 个、第 3 个……）：
   - 排在奇数位（第 1、3、5……个）的任务，直接贡献原权重 weight（正数加分，负数扣分）；
   - 排在偶数位（第 2、4、6……个）的任务，触发反直觉折算：若 weight >= 0，仅贡献 weight // 2（整除向下取整）；若 weight < 0，负负得正，贡献 -weight（即其绝对值，变成正收益！）。
4. 保底收益：允许一个任务都不选，总收益为 0。

输入输出约束：
- len(jobs) <= 50_000，坐标与权重绝对值不超过 10^9；
- 算法需在 O(N log N) 时间内完成，暴力 O(N^2) 会超时。

示例：
1. schedule_cooling_jobs([(0, 2, 10, 1), (1, 3, -8, 0), (5, 7, 6, 0)]) -> 24
   解释：第 1 个选 (0,2,10,1)（tag 为奇，下个起点 >= max(1, 1)=1），得 +10；第 2 个选 (1,3,-8,0)（偶数位且负权翻转得 +8，tag 为偶，下个起点 >= 3+2=5）；第 3 个选 (5,7,6,0)（奇数位得 +6）。总计 10 + 8 + 6 = 24。
2. schedule_cooling_jobs([(0, 3, 10, 0), (3, 5, 10, 0), (6, 8, 9, 0)]) -> 14
   解释：选 (0,3,10,0) 后冷却到 6，跳过 (3,5,10,0)，第 2 个选 (6,8,9,0)（偶数位正权折半得 9//2=4），共 14。
3. schedule_cooling_jobs([(1, 2, -5, 1), (2, 3, -20, 1)]) -> 15
   解释：第 1 个选 -5，第 2 个选 -20 翻转为 +20，总计 15。''',
    reference_solution=r'''from bisect import bisect_left


def schedule_cooling_jobs(jobs: list[tuple[int, int, int, int]]) -> int:
    valid = [j for j in jobs if j[0] < j[1]]
    n = len(valid)
    if n == 0:
        return 0
    valid.sort(key=lambda x: x[0])
    starts = [j[0] for j in valid]

    # dp_odd[i]: 在 valid[i:] 中选择（可空），且下一个选中任务处于奇数位时的最大收益
    # dp_even[i]: 在 valid[i:] 中选择（可空），且下一个选中任务处于偶数位时的最大收益
    dp_odd = [0] * (n + 1)
    dp_even = [0] * (n + 1)

    for i in range(n - 1, -1, -1):
        s, e, w, tag = valid[i]
        if tag & 1:
            nxt_min_s = e - 1 if e - 1 > s + 1 else s + 1
        else:
            nxt_min_s = e + (e - s)
        nxt = bisect_left(starts, nxt_min_s, i + 1, n)

        even_gain = (w // 2) if w >= 0 else -w

        cand_odd = w + dp_even[nxt]
        dp_odd[i] = cand_odd if cand_odd > dp_odd[i + 1] else dp_odd[i + 1]

        cand_even = even_gain + dp_odd[nxt]
        dp_even[i] = cand_even if cand_even > dp_even[i + 1] else dp_even[i + 1]

    return dp_odd[0]
''',
    test_code=r'''def run_basic_tests(func):
    assert func([(0, 2, 10, 1), (1, 3, -8, 0), (5, 7, 6, 0)]) == 24
    assert func([(0, 3, 10, 0), (3, 5, 10, 0), (6, 8, 9, 0)]) == 14
    assert func([(1, 2, -5, 1), (2, 3, -20, 1)]) == 15


def run_edge_tests(func):
    assert func([]) == 0
    assert func([(5, 5, 100, 1), (8, 2, 999, 0)]) == 0
    # 同起点多任务：奇标签不能衔接同起点（必须 >= s+1），且单负权不如不选
    assert func([(0, 1, 10, 1), (0, 1, -50, 1)]) == 10
    assert func([(0, 2, -3, 0)]) == 0
    # 负坐标与超长冷却
    assert func([(-10, -5, 7, 0), (-1, 2, 9, 1), (0, 4, -12, 0)]) == 19


def run_perf_test(func):
    import random
    import time
    import tracemalloc

    rng = random.Random(202601)
    n = 40000
    jobs = []
    for _ in range(n):
        s = rng.randint(0, 60000)
        dur = rng.randint(1, 25)
        w = rng.randint(-1000, 1000)
        tag = rng.randint(0, 10)
        jobs.append((s, s + dur, w, tag))

    t0 = time.perf_counter()
    ans = func(jobs)
    dt = time.perf_counter() - t0
    assert isinstance(ans, int) and ans > 0
    assert dt < 0.5, f"耗时过长: {dt:.3f}s"

    mem_jobs = jobs[:10000]
    tracemalloc.start()
    try:
        ans2 = func(mem_jobs)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert isinstance(ans2, int) and ans2 >= 0
    assert peak < 24 * 1024 * 1024, f"峰值内存超标: {peak / (1024 * 1024):.1f}MB"
''',
)


# ============================================================================
# ALG_02 (Hard): 周期计费与重置通行最短路
# ============================================================================
add(
    id="ALG_02",
    difficulty="Hard",
    title="周期计费与重置通行最短路",
    entry_point="min_cost_toll_path",
    prompt=r'''请实现函数：

def min_cost_toll_path(n: int, edges: list[tuple[int, int, int]], k: int) -> int:

给定一个有向加权图，节点编号 0 ~ n-1（n >= 1），edges 中每条边为 (u, v, w) 表示从 u 到 v 的有向边，基础边权 w >= 0（允许重边和自环）。旅行者从节点 0 出发，初始携带 k 张特种通行证（0 <= k <= 5），目标是到达节点 n-1 并结束行程，求最小总费用；若无法合法到达并结束行程，返回 -1。

请严格遵守以下全部反直觉规约：
1. 三步周期计费：
   旅行者维护一个周期相位 phase ∈ {0, 1, 2}，出发时 phase = 0。每次走过一条边 (u, v, w) 时，若不使用通行证：
   - 当出发前 phase == 0（周期第 1 步）：本步付费 w，走完后 phase 变为 1；
   - 当出发前 phase == 1（周期第 2 步）：本步付费 2 * w，走完后 phase 变为 2；
   - 当出发前 phase == 2（周期第 3 步）：本步付费 w // 2（向下取整），走完后 phase 变为 0。
2. 反直觉通行证规约（收费、门槛、相位重置与禁连用）：
   走过一条边 (u, v, w) 时，当且仅当同时满足以下 3 个条件，旅行者可以选择使用 1 张通行证（也可以选择不用）：
   (a) 当前剩余通行证数量 > 0；
   (b) 基础边权 w 为奇数且 w >= 5（即 w % 2 == 1 and w >= 5）；
   (c) 上一步没有使用通行证（连续两步禁止同时使用通行证；第 1 步视作上一步未使用）。
   使用通行证的效果：
   - 本条边并非免费，而是固定支付 1 元手续费；
   - 剩余通行证数量减 1；
   - 走完本步后，周期相位 phase 强制重置为 0（而非按原相位递增）。
3. 终点禁停相位约束：
   结束行程停留在节点 n-1 时，当前相位 phase 不得等于 2（即最后一步不得是“未用通行证的翻倍步”）。
   - 特别地，当 n == 1 时，初始即在终点且 phase == 0，可直接结束行程，返回 0。
   - 当 n > 1 时，允许经过节点 n-1 后继续绕行其他边再返回 n-1 以满足停机相位要求。

输入输出约束：
- 1 <= n <= 10_000，len(edges) <= 30_000，0 <= k <= 5，0 <= w <= 10^9；
- 需使用分层图 Dijkstra 在 O((V + E) log V) 内完成（状态数 6 * (k + 1) * n）。

示例：
1. min_cost_toll_path(3, [(0, 1, 2), (1, 2, 10)], 0) -> -1
   解释：走 2 步到达终点时 phase=2，违反终点禁停相位约束，且无其他路可绕，返回 -1。
2. min_cost_toll_path(3, [(0, 1, 2), (1, 2, 11)], 1) -> 3
   解释：第 1 步 (0,1,2) 不用证付费 2，phase->1；第 2 步 (1,2,11) 用证付费 1，phase 重置为 0（允许停机），总计 3。
3. min_cost_toll_path(3, [(0, 1, 5), (1, 2, 7)], 2) -> 6
   解释：两步不能连用通行证。最优方案：第 1 步 (0,1,5) 不用证按 phase=0 付费 5（phase->1）；第 2 步 (1,2,7) 用证付费 1 且 phase 重置为 0（允许停机），总计 6（优于第 1 步用证的 1+7=8）。''',
    reference_solution=r'''import heapq


def min_cost_toll_path(n: int, edges: list[tuple[int, int, int]], k: int) -> int:
    if n <= 1:
        return 0
    adj: list[list[tuple[int, int]]] = [[] for _ in range(n)]
    for u, v, w in edges:
        adj[u].append((v, w))

    # 状态编码：state = (((u * (k + 1) + rem) * 3 + phase) << 1) | prev_used
    stride_u = (k + 1) * 6
    total_states = n * stride_u
    INF = 10**30
    dist = [INF] * total_states

    start_state = (k * 3 + 0) << 1  # u=0, rem=k, phase=0, prev_used=0
    dist[start_state] = 0
    heap = [(0, start_state)]
    target = n - 1

    while heap:
        d, st = heapq.heappop(heap)
        if d != dist[st]:
            continue
        prev_used = st & 1
        tmp = st >> 1
        phase = tmp % 3
        tmp //= 3
        rem = tmp % (k + 1)
        u = tmp // (k + 1)

        if u == target and phase != 2:
            return d

        nxt_phase = 1 if phase == 0 else (2 if phase == 1 else 0)
        can_pass = (rem > 0) and (prev_used == 0)

        for v, w in adj[u]:
            # 选项 1：不使用通行证
            if phase == 0:
                step_cost = w
            elif phase == 1:
                step_cost = w << 1
            else:
                step_cost = w >> 1
            nd = d + step_cost
            nst = ((v * (k + 1) + rem) * 3 + nxt_phase) << 1
            if nd < dist[nst]:
                dist[nst] = nd
                heapq.heappush(heap, (nd, nst))

            # 选项 2：使用通行证（奇数且 >= 5，且未连用）
            if can_pass and (w & 1) and w >= 5:
                nd2 = d + 1
                nst2 = (((v * (k + 1) + (rem - 1)) * 3 + 0) << 1) | 1
                if nd2 < dist[nst2]:
                    dist[nst2] = nd2
                    heapq.heappush(heap, (nd2, nst2))

    return -1
''',
    test_code=r'''def run_basic_tests(func):
    assert func(3, [(0, 1, 2), (1, 2, 10)], 0) == -1
    assert func(3, [(0, 1, 2), (1, 2, 11)], 1) == 3
    assert func(3, [(0, 1, 5), (1, 2, 7)], 2) == 6
    # 经过终点兜自环避开 phase=2：0->1(2,p1), 1->2(2*4=8,p2), 2->2(6//2=3,p0) => 13
    assert func(3, [(0, 1, 2), (1, 2, 4), (2, 2, 6)], 0) == 13


def run_edge_tests(func):
    assert func(1, [], 0) == 0
    assert func(2, [], 3) == -1
    # w=3（奇数但 < 5）和 w=6（>=5 但偶数）均不得用通行证
    assert func(3, [(0, 1, 3), (1, 2, 6)], 5) == -1
    # w=0 边与重边
    assert func(2, [(0, 1, 100), (0, 1, 0)], 0) == 0
    # 必须跳过第 1 步不用证，把证留给第 2 步重边（且重置相位停机）
    assert func(3, [(0, 1, 5), (1, 2, 101)], 1) == 6


def run_perf_test(func):
    import random
    import time
    import tracemalloc

    rng = random.Random(202602)
    n = 4000
    edges = [(i, i + 1, rng.randint(1, 200)) for i in range(n - 1)]
    for _ in range(14000):
        u = rng.randrange(n)
        v = min(n - 1, u + rng.randint(1, 20))
        edges.append((u, v, rng.randint(0, 1000)))
    edges.append((n - 1, n - 1, 2))

    t0 = time.perf_counter()
    ans = func(n, edges, 2)
    dt = time.perf_counter() - t0
    assert isinstance(ans, int) and ans >= 0
    assert dt < 0.5, f"耗时过长: {dt:.3f}s"

    n2 = 1000
    edges2 = [(i, i + 1, rng.randint(1, 200)) for i in range(n2 - 1)]
    for _ in range(3000):
        u = rng.randrange(n2)
        v = min(n2 - 1, u + rng.randint(1, 15))
        edges2.append((u, v, rng.randint(0, 1000)))
    edges2.append((n2 - 1, n2 - 1, 2))
    tracemalloc.start()
    try:
        ans2 = func(n2, edges2, 2)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert isinstance(ans2, int) and ans2 >= 0
    assert peak < 32 * 1024 * 1024, f"峰值内存超标: {peak / (1024 * 1024):.1f}MB"
''',
)


# ============================================================================
# ALG_03 (Hard): 带事务与审计的栈式解释器
# ============================================================================
add(
    id="ALG_03",
    difficulty="Hard",
    title="带事务与审计的栈式解释器",
    entry_point="eval_stack_dsl",
    prompt=r'''请实现一个微型栈式指令语言解释器：

def eval_stack_dsl(program: list[str]) -> tuple[list[int], dict[str, int], int]:

虚拟机维护三个状态：
- 主数据栈 stack（整数列表，初始为空 []）；
- 命名寄存器字典 regs（键为只含字母/数字/下划线且不以数字开头的标识符，值为整数，初始为空 {}）；
- 不可逆审计累加器 audit（整数，初始为 0）。

程序 program 为指令行列表。对每一行先去除首尾空白；空行或以 "#" 开头的整行注释直接忽略。执行完毕后返回三元组 (stack, regs, audit)。

支持以下全部指令（严格区分大小写，且包含多条反直觉规约）：
1. PUSH <int>：将十进制整数（可带负号）压入栈顶。
2. ADD / MUL：弹出栈顶 b，再弹出次栈顶 a，将 a + b 或 a * b 压入栈顶。
3. SUB（反直觉规则 1 — 同奇反转）：弹出栈顶 b，再弹出次栈顶 a。若 a 和 b 同为奇数（a % 2 != 0 and b % 2 != 0），将 b - a 压栈；否则将 a - b 压栈。
4. DIV（反直觉规则 2 — 除零双压与向零截断）：弹出栈顶 b，再弹出次栈顶 a。
   - 若 b == 0：不报错，改为先将 a 压回栈，再压入 0（即栈顶变为 0、次栈顶变为 a）；
   - 若 b != 0：执行精确的向零截断整数除法（如 -7 DIV 2 -> -3，7 DIV -2 -> -3；大整数不得因转 float 丢精度）并压栈。
5. STORE <name>：弹出栈顶值存入 regs[name]。
6. LOAD <name>（反直觉规则 3 — 阅后减一与默认陷阱）：
   - 若 name 不在 regs 中：不报错，压入 -1，且不向 regs 中创建该键；
   - 若 name 在 regs 中：压入 regs[name] 的当前值，并立即将 regs[name] 减 1（副作用生效！）。
7. SAVE / ROLLBACK / COMMIT（嵌套事务与反直觉审计吞栈）：
   - SAVE：开启一层嵌套事务，记录此刻 stack 与 regs 的状态。
   - ROLLBACK：将 stack 与 regs 完整回滚到最近一层未关闭 SAVE 的状态（包括删除该层内新增的寄存器、恢复被修改或被 LOAD 减一的寄存器），并关闭该层事务；注意：audit 永不回滚！
   - COMMIT：关闭最近一层未关闭事务，保留当前变更；反直觉规则 4：若提交瞬间 stack 非空，自动弹出并丢弃栈顶元素 top，同时更新 audit：若 top 为奇数则 audit += top，若 top 为偶数则 audit += (-top)（即 audit -= top）。若提交瞬间 stack 为空，则不丢弃元素也不修改 audit。
8. LOOP <count_or_reg> ... END（可嵌套静态计数循环）：
   - 若参数是十进制整数，则循环体执行该次数（<= 0 则跳过循环体）；
   - 若参数是合法寄存器名，则在进入循环瞬间读取一次该寄存器（严格遵循与 LOAD 相同的规则：不存在则视作 -1 且不创建；存在则取当前值并立即将其减 1），若读到的次数 <= 0 则跳过整个循环体；
   - 跳过循环体时，循环体内部语法错误（除 LOOP/END 自身结构配对外）可以不触发运行时错误，但必须保证整段程序的 LOOP/END 严格配对。

错误处理（以下情况一律抛出 ValueError）：
- 未知指令、参数数量或格式错误（如非整数、非法寄存器名）；
- ADD / SUB / MUL / DIV / STORE 执行时栈内元素不足；
- 执行 ROLLBACK / COMMIT 时没有未关闭的事务；
- 程序执行完毕时仍有未关闭的 SAVE 事务；
- 存在未配对的 LOOP 或多余的 END。

性能要求：
- 当栈中已有大量元素（如 30_000 个）且高频执行 SAVE / PUSH / ROLLBACK 或 COMMIT（如 15_000 次）时，每次整栈深拷贝会导致 O(N^2) 超时与内存爆炸；必须使用增量撤销日志（Undo Log）实现均摊 O(1) 事务操作！

示例：
1. ["PUSH 3", "PUSH 7", "SUB"] -> ([4], {}, 0)   # 3 与 7 同奇，算 7 - 3 = 4
2. ["PUSH -7", "PUSH 2", "DIV", "PUSH 0", "DIV"] -> ([-3, 0], {}, 0)
3. ["PUSH 5", "STORE x", "SAVE", "LOAD x", "PUSH 10", "COMMIT"] -> ([5], {"x": 4}, -10)''',
    reference_solution=r'''import re

_INT_RE = re.compile(r"^[+-]?[0-9]+$")
_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_MISSING = object()


def _parse_program(program: list[str]) -> list[tuple]:
    ops: list[tuple] = []
    loop_stack: list[int] = []
    for raw in program:
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        cmd = parts[0]
        if cmd == "PUSH":
            if len(parts) != 2 or not _INT_RE.match(parts[1]):
                raise ValueError(f"非法 PUSH: {raw!r}")
            ops.append(("PUSH", int(parts[1])))
        elif cmd in ("ADD", "SUB", "MUL", "DIV", "SAVE", "ROLLBACK", "COMMIT"):
            if len(parts) != 1:
                raise ValueError(f"多余参数: {raw!r}")
            ops.append((cmd,))
        elif cmd in ("LOAD", "STORE"):
            if len(parts) != 2 or not _NAME_RE.match(parts[1]):
                raise ValueError(f"非法寄存器名: {raw!r}")
            ops.append((cmd, parts[1]))
        elif cmd == "LOOP":
            if len(parts) != 2:
                raise ValueError(f"非法 LOOP: {raw!r}")
            arg = parts[1]
            if _INT_RE.match(arg):
                loop_stack.append(len(ops))
                ops.append(("LOOP_INT", int(arg), -1))
            elif _NAME_RE.match(arg):
                loop_stack.append(len(ops))
                ops.append(("LOOP_REG", arg, -1))
            else:
                raise ValueError(f"非法 LOOP 参数: {raw!r}")
        elif cmd == "END":
            if len(parts) != 1 or not loop_stack:
                raise ValueError("多余或非法的 END")
            start_idx = loop_stack.pop()
            end_idx = len(ops)
            kind, arg, _ = ops[start_idx]
            ops[start_idx] = (kind, arg, end_idx)
            ops.append(("END", start_idx))
        else:
            raise ValueError(f"未知指令: {raw!r}")
    if loop_stack:
        raise ValueError("存在未闭合的 LOOP")
    return ops


def eval_stack_dsl(program: list[str]) -> tuple[list[int], dict[str, int], int]:
    ops = _parse_program(program)
    stack: list[int] = []
    regs: dict[str, int] = {}
    audit = 0

    # 增量撤销日志：
    # (0,)         -> 撤销一次 push（即 stack.pop()）
    # (1, val)     -> 撤销一次 pop（即 stack.append(val)）
    # (2, k, old)  -> 撤销寄存器 k 的修改（old 为 _MISSING 则删除键）
    undo_log: list[tuple] = []
    tx_marks: list[int] = []
    loop_rem: list[int] = []

    def push_val(v: int) -> None:
        stack.append(v)
        if tx_marks:
            undo_log.append((0,))

    def pop_val() -> int:
        if not stack:
            raise ValueError("栈空无法弹出")
        v = stack.pop()
        if tx_marks:
            undo_log.append((1, v))
        return v

    def set_reg(name: str, val: int) -> None:
        if tx_marks:
            old = regs.get(name, _MISSING)
            undo_log.append((2, name, old))
        regs[name] = val

    def read_reg(name: str) -> int:
        if name not in regs:
            return -1
        cur = regs[name]
        set_reg(name, cur - 1)
        return cur

    pc = 0
    n_ops = len(ops)
    while pc < n_ops:
        op = ops[pc]
        cmd = op[0]
        if cmd == "PUSH":
            push_val(op[1])
            pc += 1
        elif cmd == "ADD":
            if len(stack) < 2:
                raise ValueError("ADD 栈元素不足")
            b = pop_val()
            a = pop_val()
            push_val(a + b)
            pc += 1
        elif cmd == "MUL":
            if len(stack) < 2:
                raise ValueError("MUL 栈元素不足")
            b = pop_val()
            a = pop_val()
            push_val(a * b)
            pc += 1
        elif cmd == "SUB":
            if len(stack) < 2:
                raise ValueError("SUB 栈元素不足")
            b = pop_val()
            a = pop_val()
            push_val((b - a) if ((a & 1) and (b & 1)) else (a - b))
            pc += 1
        elif cmd == "DIV":
            if len(stack) < 2:
                raise ValueError("DIV 栈元素不足")
            b = pop_val()
            a = pop_val()
            if b == 0:
                push_val(a)
                push_val(0)
            else:
                q = abs(a) // abs(b)
                push_val(-q if (a < 0) ^ (b < 0) else q)
            pc += 1
        elif cmd == "STORE":
            v = pop_val()
            set_reg(op[1], v)
            pc += 1
        elif cmd == "LOAD":
            push_val(read_reg(op[1]))
            pc += 1
        elif cmd == "SAVE":
            tx_marks.append(len(undo_log))
            pc += 1
        elif cmd == "ROLLBACK":
            if not tx_marks:
                raise ValueError("无活跃事务可回滚")
            mark = tx_marks.pop()
            while len(undo_log) > mark:
                rec = undo_log.pop()
                kind = rec[0]
                if kind == 0:
                    stack.pop()
                elif kind == 1:
                    stack.append(rec[1])
                else:
                    _, k, old = rec
                    if old is _MISSING:
                        regs.pop(k, None)
                    else:
                        regs[k] = old
            pc += 1
        elif cmd == "COMMIT":
            if not tx_marks:
                raise ValueError("无活跃事务可提交")
            tx_marks.pop()
            if not tx_marks:
                undo_log.clear()
            if stack:
                top = pop_val()
                audit += top if (top & 1) else -top
            pc += 1
        elif cmd == "LOOP_INT":
            cnt = op[1]
            if cnt <= 0:
                pc = op[2] + 1
            else:
                loop_rem.append(cnt)
                pc += 1
        elif cmd == "LOOP_REG":
            cnt = read_reg(op[1])
            if cnt <= 0:
                pc = op[2] + 1
            else:
                loop_rem.append(cnt)
                pc += 1
        elif cmd == "END":
            rem = loop_rem[-1] - 1
            if rem > 0:
                loop_rem[-1] = rem
                pc = op[1] + 1
            else:
                loop_rem.pop()
                pc += 1

    if tx_marks:
        raise ValueError("程序结束时仍有未关闭事务")
    return stack, regs, audit
''',
    test_code=r'''def _raises(func, prog):
    try:
        func(prog)
    except ValueError:
        return True
    return False


def run_basic_tests(func):
    assert func(["# 注释", "", "PUSH 3", "PUSH 7", "SUB"]) == ([4], {}, 0)
    assert func(["PUSH -7", "PUSH 2", "DIV", "PUSH 0", "DIV"]) == ([-3, 0], {}, 0)
    assert func(["PUSH 5", "STORE x", "SAVE", "LOAD x", "PUSH 10", "COMMIT"]) == ([5], {"x": 4}, -10)
    # 嵌套事务：内层 COMMIT 改动 audit 且吞栈顶，外层 ROLLBACK 恢复栈与寄存器但保留 audit
    prog = [
        "PUSH 2", "STORE n",
        "SAVE",
        "SAVE", "LOAD n", "PUSH 3", "COMMIT",  # 栈顶 3(奇) -> audit=+3, 栈剩 [2], n=1
        "ROLLBACK",                           # 恢复栈为空, n=2, audit 仍为 3
        "LOAD n",
    ]
    assert func(prog) == ([2], {"n": 1}, 3)


def run_edge_tests(func):
    assert func([]) == ([], {}, 0)
    # LOOP 读不存在寄存器 -> -1 跳过；存在寄存器 -> 阅后减一
    assert func(["LOAD ghost", "LOOP ghost", "PUSH 999", "END"]) == ([-1], {}, 0)
    # 大整数向零截断除法不丢精度
    big = 10**30 + 3
    assert func([f"PUSH -{big}", "PUSH 2", "DIV"]) == ([-(big // 2)], {}, 0)
    # 各种错误
    assert _raises(func, ["SAVE", "PUSH 1"])
    assert _raises(func, ["COMMIT"])
    assert _raises(func, ["PUSH 1", "ADD"])
    assert _raises(func, ["LOOP 2", "PUSH 1"])
    assert _raises(func, ["END"])


def run_perf_test(func):
    import time
    import tracemalloc

    # 先压 30000 个元素，再执行 15000 次事务（交替回滚与提交）；若每次深拷贝整栈将直接超时爆内存
    prog = [
        "LOOP 30000",
        "PUSH 7",
        "END",
        "LOOP 7500",
        "SAVE",
        "PUSH 3",
        "PUSH 5",
        "SUB",
        "ROLLBACK",
        "SAVE",
        "PUSH 9",
        "COMMIT",
        "END",
    ]

    t0 = time.perf_counter()
    st, regs, audit = func(prog)
    dt = time.perf_counter() - t0
    assert len(st) == 30000 and regs == {} and audit == 7500 * 9
    assert dt < 0.5, f"耗时过长: {dt:.3f}s"

    # 嵌套 40 层深度事务 + 20000 大栈，检测是否错误拷贝整栈导致峰值内存飙升
    prog_mem = ["LOOP 20000", "PUSH 1", "END"] + ["SAVE", "PUSH 2"] * 40 + ["ROLLBACK"] * 40
    tracemalloc.start()
    try:
        st2, regs2, audit2 = func(prog_mem)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert len(st2) == 20000 and regs2 == {} and audit2 == 0
    assert peak < 16 * 1024 * 1024, f"峰值内存超标: {peak / (1024 * 1024):.1f}MB"
''',
)


# ============================================================================
# ALG_04 (Hard): 禁长与奇偶变号序列分段
# ============================================================================
add(
    id="ALG_04",
    difficulty="Hard",
    title="禁长与奇偶变号序列分段",
    entry_point="min_partition_cost",
    prompt=r'''请实现函数：

def min_partition_cost(nums: list[int], min_len: int, max_len: int, k: int) -> int | None:

将整数数组 nums 划分为若干个连续非空子段（记共分为 m 段），求最小总代价；若不存在任何合法划分方案，返回 None。

请严格遵守以下全部反直觉规约：
1. 空数组特殊处理：若 nums 为空，返回 0（视为 0 段）。若 nums 非空但 min_len < 1 或 max_len < min_len，返回 None。
2. 长度范围与 3 倍数禁区：
   每一段的长度 L 必须满足 min_len <= L <= max_len，且 L 不能是 3 的倍数（即 L % 3 != 0）。
3. 奇偶序号段反直觉计价：
   将划分出的各段从左到右编号为第 1 段、第 2 段、……、第 m 段。对于覆盖闭区间 [l, r]、长度 L = r - l + 1、元素和 S = sum(nums[l:r+1]) 的段：
   - 若为奇数段（第 1、3、5……段）：该段代价 = S - 2 * nums[l] + L * k；
   - 若为偶数段（第 2、4、6……段）：该段代价 = -S + 2 * nums[r] + L * k（注意整个段和取反，且加成项是段尾而非段首！）。
4. 总段数反奇偶锁定：
   当 nums 非空（长度 n >= 1）时，最终划分出的总段数 m 的奇偶性必须与 n 相反：
   - 若 n 为偶数，则总段数 m 必须为奇数；
   - 若 n 为奇数，则总段数 m 必须为偶数。

输入输出约束：
- len(nums) <= 60_000，1 <= min_len <= max_len <= 60_000，nums[i] 和 k 为任意整数（可正可负，绝对值 <= 10^6）；
- 需达到 O(N) 时间复杂度（如按模 3 分组维护单调队列），暴力 O(N * max_len) 将超时。

示例：
1. min_partition_cost([10, 20], 1, 2, 0) -> 10
   解释：n=2 为偶，总段数必须为奇（即 m=1）。第 1 段 [0,1] 长 2（非 3 的倍数），代价 = (10+20) - 2*10 + 0 = 10。
2. min_partition_cost([5, 1, 4], 1, 2, 0) -> -2
   解释：n=3 为奇，总段数必须为偶（m=2）。切法 [5]|[1,4] 得 (5-10)+(-5+8) = -2；切法 [5,1]|[4] 得 (6-10)+(-4+8) = 0；最小值为 -2。
3. min_partition_cost([1, 2, 3], 3, 3, 0) -> None
   解释：唯一允许长度 3 落入 3 的倍数禁区，无解。''',
    reference_solution=r'''from collections import deque


def min_partition_cost(nums: list[int], min_len: int, max_len: int, k: int) -> int | None:
    n = len(nums)
    if n == 0:
        return 0
    if min_len < 1 or max_len < min_len:
        return None

    pref = [0] * (n + 1)
    acc = 0
    for i, x in enumerate(nums):
        acc += x
        pref[i + 1] = acc

    INF = 10**30
    dp_even = [INF] * (n + 1)  # 分为偶数段的最小代价
    dp_odd = [INF] * (n + 1)   # 分为奇数段的最小代价
    dp_even[0] = 0

    # 按 j % 3 分 3 组，各维护转移到奇数段(来自 dp_even)和转移到偶数段(来自 dp_odd)的单调递增队列
    # 存储 (j, val)
    q_to_odd: list[deque[tuple[int, int]]] = [deque(), deque(), deque()]
    q_to_even: list[deque[tuple[int, int]]] = [deque(), deque(), deque()]

    for i in range(1, n + 1):
        # 新进入窗口的下标 j_in = i - min_len
        j_in = i - min_len
        if j_in >= 0:
            r = j_in % 3
            if dp_even[j_in] < INF:
                v_odd = dp_even[j_in] - pref[j_in] - (nums[j_in] << 1) - j_in * k
                dq = q_to_odd[r]
                while dq and dq[-1][1] >= v_odd:
                    dq.pop()
                dq.append((j_in, v_odd))
            if dp_odd[j_in] < INF:
                v_even = dp_odd[j_in] + pref[j_in] - j_in * k
                dq = q_to_even[r]
                while dq and dq[-1][1] >= v_even:
                    dq.pop()
                dq.append((j_in, v_even))

        # 淘汰窗口外下标 < i - max_len
        left_bound = i - max_len
        cur_mod = i % 3
        best_o = INF
        best_e = INF
        for r in range(3):
            dqo = q_to_odd[r]
            while dqo and dqo[0][0] < left_bound:
                dqo.popleft()
            dqe = q_to_even[r]
            while dqe and dqe[0][0] < left_bound:
                dqe.popleft()
            if r != cur_mod:
                if dqo and dqo[0][1] < best_o:
                    best_o = dqo[0][1]
                if dqe and dqe[0][1] < best_e:
                    best_e = dqe[0][1]

        ik = i * k
        if best_o < INF:
            dp_odd[i] = best_o + pref[i] + ik
        if best_e < INF:
            dp_even[i] = best_e - pref[i] + (nums[i - 1] << 1) + ik

    ans = dp_odd[n] if (n % 2 == 0) else dp_even[n]
    return None if ans >= INF else ans
''',
    test_code=r'''def run_basic_tests(func):
    assert func([10, 20], 1, 2, 0) == 10
    assert func([5, 1, 4], 1, 2, 0) == -2
    assert func([5, 1, 4], 1, 2, 1) == 1
    assert func([2, -3, 5, -1], 1, 4, 2) == -3


def run_edge_tests(func):
    assert func([], 1, 5, 10) == 0
    assert func([1, 2, 3], 3, 3, 0) is None
    # 单元素：n=1(奇) 需偶数段，不可能非空划出偶数段，故无解
    assert func([42], 1, 1, 0) is None
    # 非法范围
    assert func([1, 2], 3, 2, 0) is None
    assert func([1, 2], 0, 2, 0) is None


def run_perf_test(func):
    import random
    import time
    import tracemalloc

    rng = random.Random(202604)
    n = 50000
    nums = [rng.randint(-500, 500) for _ in range(n)]

    t0 = time.perf_counter()
    ans = func(nums, 2, 15000, 3)
    dt = time.perf_counter() - t0
    assert isinstance(ans, int)
    assert dt < 0.5, f"耗时过长: {dt:.3f}s"

    nums_mem = nums[:8000]
    tracemalloc.start()
    try:
        ans2 = func(nums_mem, 2, 3000, 3)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert isinstance(ans2, int)
    assert peak < 24 * 1024 * 1024, f"峰值内存超标: {peak / (1024 * 1024):.1f}MB"
''',
)


# ============================================================================
# ALG_05 (Extreme): 环区清算与跨区变税收益
# ============================================================================
add(
    id="ALG_05",
    difficulty="Extreme",
    title="环区清算与跨区变税收益",
    entry_point="max_cycle_tax_profit",
    prompt=r'''请实现函数：

def max_cycle_tax_profit(
    n: int,
    edges: list[tuple[int, int, int]],
    node_bonus: list[int],
    start: int,
) -> int | None:

给定一个 n 个节点（编号 0 ~ n-1）的有向图，node_bonus[u] 为节点 u 的基础收益（可正、零、负），edges 中每条有向边 (u, v, tax) 表示从 u 到 v 的通道及基础通行税 tax >= 0（允许重边和自环）。

首先将图分解为若干极大强连通分量（SCC）。定义每个 SCC 的类型：
- 若某 SCC 包含至少 2 个节点，或仅含 1 个节点但该节点存在指向自身的自环边 (u, u, tax)，则称该 SCC 为“环区”；
- 否则（恰含 1 个节点且无自环），称该 SCC 为“孤立站”。

你从 start 所在的 SCC 出发，沿缩点后的有向无环图（DAG）走一条路径（可以原地不动，即只停留在起点 SCC），最终在某个 SCC 停机，要求最大化总净收益。请严格遵守以下全部反直觉规约：
1. SCC 内部打包清算规则（只要路径经过该 SCC，就获得以下固定净值）：
   - 若为孤立站 {u}：净值 = node_bonus[u]（即使为负也必须收取）。
   - 若为环区 C（设节点数为 |C|）：
     (a) 环区内所有 node_bonus[u] > 0 的节点收益全部累加；
     (b) 环区内凡是“节点编号 u 为偶数且 node_bonus[u] < 0”的节点视为强制扣缴节点，必须全部累加扣除；编号为奇数且 node_bonus[u] < 0 的节点直接忽略不扣；
     (c) 找出所有两端都在 C 内部的有向边（含自环），记其中最小的 tax 为 min_in_tax：
         - 若 min_in_tax 为奇数：触发审计冻结，该环区净值额外扣除 min_in_tax * |C|；
         - 若 min_in_tax 为偶数：触发退税补贴，该环区净值额外加上 min_in_tax。
2. 跨区边变税规则：
   经过一条从 SCC A 指向不同 SCC B 的原图有向边 (u, v, tax) 时，会扣除“实际税费” eff_tax，判定规则如下：
   - 定义条件 P：A 是环区且 B 也是环区（连续环区）；
   - 定义条件 Q：原端点编号 u 和 v 奇偶性相同（(u % 2) == (v % 2)）；
   - 若 P 与 Q 同时成立：两者互相抵消，eff_tax = tax；
   - 若仅 P 成立：eff_tax = 2 * tax；
   - 若仅 Q 成立：eff_tax = tax // 2（向下取整）；
   - 若两者皆不成立：eff_tax = tax。
   （注意：同一对 SCC 之间可能有多条不同原边，走其中任意一条均可，应取使 eff_tax 最小的那条。）
3. 禁止环区停机规则：
   路径最终停留的 SCC 必须是“孤立站”！若从 start 出发无法到达任何孤立站（含 start 自身在环区且无路通往任何孤立站），返回 None。

输入输出约束：
- 1 <= n <= 50_000，len(edges) <= 150_000，0 <= start < n，0 <= tax <= 10^9，|node_bonus[u]| <= 10^9；
- 注意图可能退化为深度 50_000 的长链，请勿使用易触发 RecursionError 的递归 Tarjan/DFS，需在 O(N + M) 内完成。

示例：
1. 节点 0<->1 构成环区（边 (0,1,4),(1,0,6)），出边 (1,2,5) 到孤立站 2；node_bonus = [-10, -7, 20]，start = 0：
   - 环区 {0,1}：正权 0，偶数负权 node 0 扣 10（node 1 奇数负权忽略），min_in_tax=4(偶) 补贴 +4 -> 环区净值 = -6；
   - 跨区边 (1,2,5)：A 为环区 B 为孤立站（P 假），1 和 2 奇偶不同（Q 假）-> eff_tax = 5；
   - 孤立站 {2} 净值 = 20；总收益 = -6 - 5 + 20 = 9。
2. 仅节点 0 带自环 (0,0,3)，node_bonus=[100]，start=0 -> None（0 是环区，无法在孤立站停机）。''',
    reference_solution=r'''def max_cycle_tax_profit(
    n: int,
    edges: list[tuple[int, int, int]],
    node_bonus: list[int],
    start: int,
) -> int | None:
    if n <= 0 or not (0 <= start < n):
        return None

    # CSR 风格邻接表以节省内存与提升速度
    out_deg = [0] * n
    has_self = [False] * n
    for u, v, _ in edges:
        out_deg[u] += 1
        if u == v:
            has_self[u] = True

    head = [0] * (n + 1)
    for i in range(n):
        head[i + 1] = head[i] + out_deg[i]
    to = [0] * len(edges)
    cur_pos = head[:-1]
    for u, v, _ in edges:
        p = cur_pos[u]
        to[p] = v
        cur_pos[u] = p + 1

    # 迭代 Tarjan 求强连通分量（严格避免递归爆栈）
    disc = [-1] * n
    low = [0] * n
    on_stack = bytearray(n)
    st: list[int] = []
    comp_id = [-1] * n
    comp_count = 0
    timer = 0

    call_u: list[int] = []
    call_idx: list[int] = []

    for root in range(n):
        if disc[root] != -1:
            continue
        disc[root] = low[root] = timer
        timer += 1
        st.append(root)
        on_stack[root] = 1
        call_u.append(root)
        call_idx.append(head[root])

        while call_u:
            u = call_u[-1]
            ei = call_idx[-1]
            end_i = head[u + 1]
            if ei < end_i:
                call_idx[-1] = ei + 1
                v = to[ei]
                if disc[v] == -1:
                    disc[v] = low[v] = timer
                    timer += 1
                    st.append(v)
                    on_stack[v] = 1
                    call_u.append(v)
                    call_idx.append(head[v])
                elif on_stack[v]:
                    if disc[v] < low[u]:
                        low[u] = disc[v]
            else:
                call_u.pop()
                call_idx.pop()
                if call_u:
                    parent = call_u[-1]
                    if low[u] < low[parent]:
                        low[parent] = low[u]
                if low[u] == disc[u]:
                    cid = comp_count
                    comp_count += 1
                    while True:
                        w = st.pop()
                        on_stack[w] = 0
                        comp_id[w] = cid
                        if w == u:
                            break

    # Tarjan 生成的 comp_id 天然满足逆拓扑序（边只从较大的 comp_id 指向较小的 comp_id）
    comp_size = [0] * comp_count
    comp_self = bytearray(comp_count)
    for u in range(n):
        c = comp_id[u]
        comp_size[c] += 1
        if has_self[u]:
            comp_self[c] = 1

    is_cycle = [comp_size[c] >= 2 or bool(comp_self[c]) for c in range(comp_count)]

    INF = 10**30
    min_in_tax = [INF] * comp_count
    comp_val = [0] * comp_count

    for u in range(n):
        c = comp_id[u]
        b = node_bonus[u]
        if not is_cycle[c]:
            comp_val[c] = b
        else:
            if b > 0:
                comp_val[c] += b
            elif b < 0 and (u & 1) == 0:
                comp_val[c] += b

    # 扫描原边：更新环区 min_in_tax，收集跨区变税边（按起点 SCC 分组）
    dag_adj: list[list[tuple[int, int]]] = [[] for _ in range(comp_count)]
    for u, v, tax in edges:
        cu = comp_id[u]
        cv = comp_id[v]
        if cu == cv:
            if tax < min_in_tax[cu]:
                min_in_tax[cu] = tax
        else:
            p_flag = is_cycle[cu] and is_cycle[cv]
            q_flag = ((u ^ v) & 1) == 0
            if p_flag and q_flag:
                eff = tax
            elif p_flag:
                eff = tax << 1
            elif q_flag:
                eff = tax >> 1
            else:
                eff = tax
            dag_adj[cu].append((cv, eff))

    for c in range(comp_count):
        if is_cycle[c]:
            mt = min_in_tax[c]
            if mt & 1:
                comp_val[c] -= mt * comp_size[c]
            else:
                comp_val[c] += mt

    # 按逆 Tarjan 编号（从 comp_id[start] 向下到 0）做 DAG 最长路
    start_c = comp_id[start]
    NEG_INF = -10**30
    dp = [NEG_INF] * comp_count
    dp[start_c] = comp_val[start_c]
    ans = NEG_INF

    for c in range(start_c, -1, -1):
        cur = dp[c]
        if cur == NEG_INF:
            continue
        if not is_cycle[c] and cur > ans:
            ans = cur
        for nxt, eff in dag_adj[c]:
            cand = cur - eff + comp_val[nxt]
            if cand > dp[nxt]:
                dp[nxt] = cand

    return None if ans == NEG_INF else ans
''',
    test_code=r'''def run_basic_tests(func):
    assert func(3, [(0, 1, 4), (1, 0, 6), (1, 2, 5)], [-10, -7, 20], 0) == 9
    # 连续环区 + 同奇偶抵消 vs 不同奇偶翻倍：
    # C1={0,1}(in_tax=2偶 -> +2, val=10+2=12), C2={2,3}(in_tax=3奇 -> -6, val=20-6=14), 站4(val=5)
    # 跨边 (0,2,10) 同偶+双环 -> 抵消=10；(1,2,10) 异奇偶+双环 -> 翻倍=20；应走 (0,2,10)
    # 跨边 (2,4,8) 单环+同偶 -> 减半=4；总计 12 - 10 + 14 - 4 + 5 = 17
    edges = [(0, 1, 2), (1, 0, 2), (2, 3, 3), (3, 2, 5), (0, 2, 10), (1, 2, 10), (2, 4, 8)]
    assert func(5, edges, [10, 0, 20, -9, 5], 0) == 17
    # 起点就是孤立站且往外走反而亏，原地停机最优
    assert func(2, [(0, 1, 50)], [10, 20], 0) == 10


def run_edge_tests(func):
    # 单点自环即环区，无法在孤立站停机
    assert func(1, [(0, 0, 3)], [100], 0) is None
    # 单点无自环，原地停机（即使收益为负也合法）
    assert func(1, [], [-5], 0) == -5
    # 不可达孤立站不能影响结果
    assert func(3, [(0, 1, 1), (1, 0, 1)], [50, 50, 999], 0) is None
    # 自环奇数税扣 min_in_tax * 1，再经同奇偶边去孤立站
    # node 0 自环 tax=5(奇) -> val=10-5=5；边 (0,2,7) 同偶非双环 -> eff=3；node 2 val=-10 -> 5-3-10=-8
    assert func(3, [(0, 0, 5), (0, 2, 7)], [10, 999, -10], 0) == -8


def run_perf_test(func):
    import random
    import time
    import tracemalloc

    rng = random.Random(202605)
    n = 30000
    edges = []
    # 长链(深 30000)击穿递归 Tarjan/DFS + 每隔 100 节点构造小环
    for i in range(n - 1):
        edges.append((i, i + 1, rng.randint(0, 100)))
        if i % 100 == 50:
            edges.append((i + 1, i - 2, rng.randint(0, 100)))
    for _ in range(30000):
        u = rng.randrange(n - 1)
        v = min(n - 1, u + rng.randint(1, 30))
        edges.append((u, v, rng.randint(0, 1000)))
    bonuses = [rng.randint(-500, 500) for _ in range(n)]

    t0 = time.perf_counter()
    ans = func(n, edges, bonuses, 0)
    dt = time.perf_counter() - t0
    assert isinstance(ans, int)
    assert dt < 0.5, f"耗时过长: {dt:.3f}s"

    n2 = 5000
    edges2 = [(i, i + 1, rng.randint(0, 100)) for i in range(n2 - 1)]
    for i in range(50, n2 - 1, 100):
        edges2.append((i + 1, i - 2, rng.randint(0, 100)))
    bonuses2 = bonuses[:n2]
    tracemalloc.start()
    try:
        ans2 = func(n2, edges2, bonuses2, 0)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert isinstance(ans2, int)
    assert peak < 24 * 1024 * 1024, f"峰值内存超标: {peak / (1024 * 1024):.1f}MB"
''',
)


# -*- coding: utf-8 -*-
"""第 1 轮后 5 道极难算法题（ALG_06 ~ ALG_10，全部为 Extreme）。"""




def add(**kw):
    kw.setdefault("category", "Algorithm")
    kw.setdefault("difficulty", "Extreme")
    kw.setdefault("buggy_code", "")
    PROBLEMS.append(kw)


# ============================================================================
# ALG_06 (Extreme): 湮灭异或与奇偶偏序计分
# ============================================================================
add(
    id="ALG_06",
    title="湮灭异或与奇偶偏序计分",
    entry_point="solve_window_dominance",
    prompt=r'''请实现函数：

def solve_window_dominance(
    points: list[tuple[int, int, int]],
    queries: list[tuple[int, int, int]],
) -> list[int]:

给定平面上的 N 个数据点 points，每个点为 (x, y, val)，其中 x, y 为任意整数（可为负，坐标可重复），val 为非负整数；再给定 Q 个查询 queries，每个查询为 (qx, qy, mode)，其中 mode 只能取 0 或 1。按输入顺序返回每个查询的整数得分。

请严格遵守以下全部反直觉规约：
1. 重叠坐标成对湮灭与异或合并（预处理阶段）：
   先将 points 中所有坐标 (x, y) 完全相同的点归为一组：
   - 若某坐标 (x, y) 在 points 中出现了偶数次（2、4、6……次），则该坐标发生“成对湮灭”，所有位于该坐标的点全部消失，不再参与任何查询；
   - 若某坐标 (x, y) 出现了奇数次（1、3、5……次），则该坐标保留为一个幸存合并点，其有效权值 eff_val 等于该坐标所有输入点的 val 的按位异或和（XOR），而非算术和！
2. 双模式不对称激活区域：
   对查询 (qx, qy, mode)，一个幸存合并点 (x, y, eff_val) 被该查询激活的条件为：
   - 若 mode == 0：满足 x <= qx 且 y <= qy（两侧均含等号）；
   - 若 mode == 1：满足 x >= qx 且 y < qy（x 含等号，y 严格小于！）。
3. 坐标和奇偶翻转计分：
   对每个查询，累加所有被它激活的幸存合并点的贡献（无任何激活点时得分为 0）：
   - 若该幸存点的 (x + y) 与查询坐标的 (qx + qy) 奇偶性相同（即 (x + y - qx - qy) % 2 == 0），贡献 +eff_val；
   - 若奇偶性不同，贡献 -eff_val（最终得分可为负数）。

输入输出约束：
- len(points) <= 60_000，len(queries) <= 60_000，|x|, |y|, |qx|, |qy| <= 10^9，0 <= val <= 10^9，mode ∈ {0, 1}；
- 需达到 O((N + Q) log(N + Q)) 复杂度（如离线扫描线 + 坐标压缩 + 树状数组），暴力 O(N * Q) 将超时。

示例：
1. points = [(1, 2, 10), (1, 2, 6), (1, 2, 1), (2, 2, 5), (3, 3, 7), (3, 3, 7)]
   预处理：(1,2) 出现 3 次(奇) -> eff_val = 10 ^ 6 ^ 1 = 13，坐标和 3(奇)；(2,2) 出现 1 次 -> eff_val = 5，坐标和 4(偶)；(3,3) 出现 2 次(偶) -> 湮灭。
   - 查询 (2, 2, 0)（坐标和 4 偶）：激活 (1,2) 贡献 -13，激活 (2,2) 贡献 +5，结果 -8；
   - 查询 (1, 3, 1)（坐标和 4 偶）：要求 x>=1 且 y<3，激活 (1,2) 贡献 -13，激活 (2,2) 贡献 +5，结果 -8；
   - 查询 (1, 2, 1)（坐标和 3 奇）：要求 x>=1 且 y<2，无点满足，结果 0。''',
    reference_solution=r'''from bisect import bisect_left, bisect_right


def solve_window_dominance(
    points: list[tuple[int, int, int]],
    queries: list[tuple[int, int, int]],
) -> list[int]:
    q_len = len(queries)
    if q_len == 0:
        return []
    if not points:
        return [0] * q_len

    # 1. 重叠坐标计数与异或聚合（用单个 int 打包：最低位为出现次数奇偶，其余位为 val 异或和）
    agg: dict[tuple[int, int], int] = {}
    for x, y, val in points:
        key = (x, y)
        packed = (val << 1) | 1
        prev = agg.get(key)
        agg[key] = packed if prev is None else (prev ^ packed)

    survivors: list[tuple[int, int, int]] = []
    ys_set: set[int] = set()
    for (x, y), packed in agg.items():
        if packed & 1:
            survivors.append((x, y, packed >> 1))
            ys_set.add(y)

    if not survivors:
        return [0] * q_len

    ys = sorted(ys_set)
    m = len(ys)
    y_to_idx = {y: i + 1 for i, y in enumerate(ys)}

    q0: list[tuple[int, int, int]] = []
    q1: list[tuple[int, int, int]] = []
    for idx, (qx, qy, mode) in enumerate(queries):
        if mode == 0:
            q0.append((qx, qy, idx))
        else:
            q1.append((qx, qy, idx))

    ans = [0] * q_len
    survivors.sort(key=lambda p: p[0])

    # 2. 处理 mode == 0: x <= qx 且 y <= qy
    if q0:
        q0.sort(key=lambda q: q[0])
        bit0 = [0] * (m + 1)  # 存 (x+y) 偶数的点
        bit1 = [0] * (m + 1)  # 存 (x+y) 奇数的点
        p_idx = 0
        n_surv = len(survivors)

        for qx, qy, orig_idx in q0:
            while p_idx < n_surv and survivors[p_idx][0] <= qx:
                px, py, pval = survivors[p_idx]
                p_idx += 1
                i = y_to_idx[py]
                bit = bit1 if ((px + py) & 1) else bit0
                while i <= m:
                    bit[i] += pval
                    i += i & -i

            pos = bisect_right(ys, qy)
            s0 = 0
            s1 = 0
            i = pos
            while i > 0:
                s0 += bit0[i]
                s1 += bit1[i]
                i -= i & -i
            ans[orig_idx] = (s1 - s0) if ((qx + qy) & 1) else (s0 - s1)

    # 3. 处理 mode == 1: x >= qx 且 y < qy
    if q1:
        q1.sort(key=lambda q: q[0], reverse=True)
        bit0 = [0] * (m + 1)
        bit1 = [0] * (m + 1)
        p_idx = len(survivors) - 1

        for qx, qy, orig_idx in q1:
            while p_idx >= 0 and survivors[p_idx][0] >= qx:
                px, py, pval = survivors[p_idx]
                p_idx -= 1
                i = y_to_idx[py]
                bit = bit1 if ((px + py) & 1) else bit0
                while i <= m:
                    bit[i] += pval
                    i += i & -i

            pos = bisect_left(ys, qy)  # 严格小于 qy 的元素个数
            s0 = 0
            s1 = 0
            i = pos
            while i > 0:
                s0 += bit0[i]
                s1 += bit1[i]
                i -= i & -i
            ans[orig_idx] = (s1 - s0) if ((qx + qy) & 1) else (s0 - s1)

    return ans
''',
    test_code=r'''def run_basic_tests(func):
    pts = [(1, 2, 10), (1, 2, 6), (1, 2, 1), (2, 2, 5), (3, 3, 7), (3, 3, 7)]
    assert func(pts, [(2, 2, 0), (1, 3, 1), (1, 2, 1)]) == [-8, -8, 0]
    # 负坐标与异或结果为 0 但点仍存在（贡献 0）
    pts2 = [(-3, -2, 8), (-3, -2, 4), (-3, -2, 12), (-1, 0, 9)]
    assert func(pts2, [(0, 0, 0), (-3, 1, 1)]) == [-9, -9]
    # 不同奇偶查询同一激活集得互为相反数
    assert func([(0, 0, 15)], [(0, 0, 0), (1, 0, 0), (0, 1, 1)]) == [15, -15, -15]


def run_edge_tests(func):
    assert func([], [(0, 0, 0), (1, 1, 1)]) == [0, 0]
    assert func([(1, 1, 5)], []) == []
    # 全部成对湮灭
    assert func([(5, 5, 10), (5, 5, 20), (-10**9, 10**9, 3), (-10**9, 10**9, 9)], [(10**9, 10**9, 0)]) == [0]
    # mode=1 的 x 边界含等号、y 边界严格小于
    assert func([(10, 5, 7), (10, 4, 11)], [(10, 5, 1)]) == [-11]


def run_perf_test(func):
    import random
    import time
    import tracemalloc

    rng = random.Random(202606)
    n, q = 25000, 25000
    pts = [(rng.randint(-100000, 100000), rng.randint(-100000, 100000), rng.randint(0, 10000)) for _ in range(n)]
    # 混入若干重复点测试湮灭与异或
    for i in range(0, 3000, 3):
        x, y, _ = pts[i]
        pts.append((x, y, rng.randint(0, 10000)))
    queries = [(rng.randint(-100000, 100000), rng.randint(-100000, 100000), i & 1) for i in range(q)]

    t0 = time.perf_counter()
    res = func(pts, queries)
    dt = time.perf_counter() - t0
    assert len(res) == q and all(isinstance(v, int) for v in res)
    assert dt < 0.5, f"耗时过长: {dt:.3f}s"

    pts_m, q_m = pts[:2500], queries[:2500]
    tracemalloc.start()
    try:
        res2 = func(pts_m, q_m)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert len(res2) == len(q_m)
    assert peak < 24 * 1024 * 1024, f"峰值内存超标: {peak / (1024 * 1024):.1f}MB"
''',
)


# ============================================================================
# ALG_07 (Extreme): 阵营屏蔽多模式共振切分
# ============================================================================
add(
    id="ALG_07",
    title="阵营屏蔽多模式共振切分",
    entry_point="max_token_harvest",
    prompt=r'''请实现函数：

def max_token_harvest(text: str, patterns: list[tuple[str, int, int]]) -> int:

给定仅包含小写英文字母 "a"~"z" 的文本 text（长度 n），以及模式规则列表 patterns。每条规则为三元组 (pat, score, flag)，其中 pat 为非空小写字母串，score 为任意整数（可正、零、负），flag 为阵营编号（仅限 0 或 1）。

你需要从 text 中选出若干次模式命中片段（每次命中由闭区间 [l, r] 及其对应的规则确定，且 text[l:r+1] == pat），按结束下标 r 严格递增排列（允许选 0 个片段，总分保底为 0），最大化总得分。

请严格遵守以下全部反直觉规约：
1. 重复模式合并规则（预处理）：
   若 patterns 中出现多个完全相同的 pat 字符串，不覆盖也不忽略，而是按出现顺序合并为唯一一条规则：score 累加，flag 按位异或（flag_merged = f1 ^ f2 ^ ...）。
2. 同阵营最长后缀屏蔽规则（核心规约）：
   在文本的每一个结束位置 r（0 <= r < n）：
   - 在所有“能够匹配 text 以 r 结尾后缀”且合并后 flag == 0 的规则中，你**只允许**使用长度最长（len(pat) 最大）的那一条作为该位置 r 的 0 号阵营候选，其余较短的 0 号阵营后缀规则在位置 r 上全部被屏蔽禁用！
   - 同理，在所有“能够匹配 text 以 r 结尾后缀”且合并后 flag == 1 的规则中，你**只允许**使用长度最长的那一条作为该位置 r 的 1 号阵营候选！
   （注意：同一结束位置 r 上，最长 0 号阵营候选与最长 1 号阵营候选互不屏蔽，最多各有 1 条候选。）
3. 不对称重叠规则：
   设相邻两次选中的命中片段依次为前项 ([l1, r1], flag1) 与后项 ([l2, r2], flag2)，必须满足 r2 > r1，且：
   - 若 flag1 == 0：严格禁止重叠，必须满足 l2 > r1；
   - 若 flag1 == 1：当且仅当两段长度均 >= 2（即 r1 - l1 + 1 >= 2 且 r2 - l2 + 1 >= 2）时，允许首尾共享恰好 1 个字符，即 l2 >= r1；否则仍必须满足 l2 > r1。
4. 同频反噬、异频双倍与首尾税：
   对选出的每个片段（设其规则分数为 score，阵营为 flag）：
   - 若它是整个序列选出的第 1 个片段：基础得分为 score；
   - 否则，比较它与紧邻前一个选中片段的阵营 flag_prev：
     - 若 flag == flag_prev（同阵营连击）：触发同频反噬，基础得分变为 -abs(score)（注意：即使 score 本身是负数，依然得 -abs(score) 即扣分！）；
     - 若 flag != flag_prev（异阵营交替）：触发异频增益，基础得分变为 score * 2。
   - 首尾位置附加税：若该片段触及文本首字符或尾字符（即 l == 0 或 r == n - 1），在算完上述基础得分后再额外减去 5（若同时满足 l == 0 且 r == n - 1，也只减一次 5）。

输入输出约束：
- len(text) <= 40_000，sum(len(pat)) <= 40_000；
- 需使用 Aho-Corasick 自动机沿 fail 链传递两阵营最长匹配 + O(N) 线性前缀最值 DP，复杂度 O(N + sum(|pat|))。

示例：
1. text = "xabcde", patterns = [("abc", 10, 1), ("cde", 8, 0)]
   - 选中 [1,3] "abc"(flag=1, 长3, 不触首尾)：第 1 项得 +10；
   - 选中 [3,5] "cde"(flag=0, 长3, 与前项共享下标 3 合法，异阵营双倍得 16，但触尾 r=5 扣税 5 -> +11)；
   - 总计 21。
2. text = "xababx", patterns = [("ab", 10, 0), ("bab", 1, 0)]
   - 在 r=4（"xabab"）："bab"(长3) 屏蔽了同为 flag=0 的 "ab"(长2)，因此在 r=4 无法选用 "ab"，只能用 "bab"(分1)；选 [1,2] "ab" 后若再选 [2,4] "bab" 会重叠非法，故只能单选 [1,2] "ab" 得 10。
3. text = "aaa", patterns = [("a", 4, 0)] -> 4
   解释：r=0 和 r=2 触及首尾各扣税 5 得 -1；仅选中间 r=1 的 "a" 不触首尾得 4。''',
    reference_solution=r'''from collections import deque


def max_token_harvest(text: str, patterns: list[tuple[str, int, int]]) -> int:
    n = len(text)
    if n == 0 or not patterns:
        return 0

    # 1. 合并重复模式串
    merged: dict[str, list[int]] = {}
    for pat, score, flag in patterns:
        if not pat:
            continue
        rec = merged.get(pat)
        if rec is None:
            merged[pat] = [score, flag & 1]
        else:
            rec[0] += score
            rec[1] ^= (flag & 1)

    if not merged:
        return 0

    # 2. 构建 Aho-Corasick 自动机（字典转移，省内存且快）
    next_edges: list[dict[int, int]] = [{}]
    # best0[u] / best1[u]: (length, score) 或 None
    best0: list[tuple[int, int] | None] = [None]
    best1: list[tuple[int, int] | None] = [None]

    for pat, (score, flag) in merged.items():
        u = 0
        for ch in pat.encode("ascii"):
            c = ch - 97
            nxt = next_edges[u].get(c)
            if nxt is None:
                nxt = len(next_edges)
                next_edges[u][c] = nxt
                next_edges.append({})
                best0.append(None)
                best1.append(None)
            u = nxt
        if flag == 0:
            best0[u] = (len(pat), score)
        else:
            best1[u] = (len(pat), score)

    num_states = len(next_edges)
    fail = [0] * num_states
    q: deque[int] = deque()
    for c, nxt in next_edges[0].items():
        fail[nxt] = 0
        q.append(nxt)

    while q:
        u = q.popleft()
        fu = fail[u]
        if best0[u] is None:
            best0[u] = best0[fu]
        if best1[u] is None:
            best1[u] = best1[fu]
        for c, v in next_edges[u].items():
            f = fu
            while f and c not in next_edges[f]:
                f = fail[f]
            fail[v] = next_edges[f].get(c, 0)
            q.append(v)

    # 3. 线性扫描 + 3 路前缀最大值 DP
    # pref0[k]: 前 k 个字符(0..k-1)中最后选中 flag=0 的最大得分
    # pref1_ge2[k]: 最后选中 flag=1 且长度 >= 2 的最大得分
    # pref1_eq1[k]: 最后选中 flag=1 且长度 == 1 的最大得分
    NEG_INF = -10**30
    pref0 = [NEG_INF] * (n + 1)
    pref1_ge2 = [NEG_INF] * (n + 1)
    pref1_eq1 = [NEG_INF] * (n + 1)

    ans = 0
    u = 0
    text_bytes = text.encode("ascii")

    for i, b in enumerate(text_bytes):
        c = b - 97
        while u and c not in next_edges[u]:
            u = fail[u]
        u = next_edges[u].get(c, 0)

        k = i + 1
        cur0 = NEG_INF
        cur1_ge2 = NEG_INF
        cur1_eq1 = NEG_INF

        # 候选 0 号阵营
        b0 = best0[u]
        if b0 is not None:
            length, sc = b0
            l = i - length + 1
            tax = 5 if (l == 0 or i == n - 1) else 0
            best_val = sc - tax
            p0 = pref0[l]
            if p0 > NEG_INF:
                v = p0 - abs(sc) - tax
                if v > best_val:
                    best_val = v
            p1e = pref1_eq1[l]
            if p1e > NEG_INF:
                v = p1e + (sc << 1) - tax
                if v > best_val:
                    best_val = v
            # flag_prev=1 且前项长度>=2：若当前长度>=2 允许共享 1 字符（查 l+1）
            p1g = pref1_ge2[l + 1] if length >= 2 else pref1_ge2[l]
            if p1g > NEG_INF:
                v = p1g + (sc << 1) - tax
                if v > best_val:
                    best_val = v
            cur0 = best_val
            if cur0 > ans:
                ans = cur0

        # 候选 1 号阵营
        b1 = best1[u]
        if b1 is not None:
            length, sc = b1
            l = i - length + 1
            tax = 5 if (l == 0 or i == n - 1) else 0
            best_val = sc - tax
            p0 = pref0[l]
            if p0 > NEG_INF:
                v = p0 + (sc << 1) - tax
                if v > best_val:
                    best_val = v
            p1e = pref1_eq1[l]
            if p1e > NEG_INF:
                v = p1e - abs(sc) - tax
                if v > best_val:
                    best_val = v
            p1g = pref1_ge2[l + 1] if length >= 2 else pref1_ge2[l]
            if p1g > NEG_INF:
                v = p1g - abs(sc) - tax
                if v > best_val:
                    best_val = v
            if length >= 2:
                cur1_ge2 = best_val
            else:
                cur1_eq1 = best_val
            if best_val > ans:
                ans = best_val

        prev = pref0[i]
        pref0[k] = cur0 if cur0 > prev else prev
        prev = pref1_ge2[i]
        pref1_ge2[k] = cur1_ge2 if cur1_ge2 > prev else prev
        prev = pref1_eq1[i]
        pref1_eq1[k] = cur1_eq1 if cur1_eq1 > prev else prev

    return ans
''',
    test_code=r'''def run_basic_tests(func):
    assert func("xabcde", [("abc", 10, 1), ("cde", 8, 0)]) == 21
    assert func("xababx", [("ab", 10, 0), ("bab", 1, 0)]) == 10
    assert func("aaa", [("a", 4, 0)]) == 4
    # 重复模式合并：score 累加，flag 异或 (0^1=1)
    assert func("xabcde", [("abc", 4, 0), ("abc", 6, 1), ("cde", 8, 0)]) == 21


def run_edge_tests(func):
    assert func("", [("a", 10, 0)]) == 0
    assert func("abcdef", []) == 0
    # 长度 1 的 flag=1 不允许共享 1 字符（不能自己跟自己重叠，也不能与后项共享）
    assert func("xabx", [("a", 10, 1), ("ab", 10, 0)]) == 10
    # 同频反噬即使是负权也扣 abs(score)，且首尾同时触及只扣 1 次 5
    assert func("ab", [("ab", 6, 0)]) == 1
    assert func("xababx", [("ab", -10, 0), ("ab", 0, 0)]) == 0


def run_perf_test(func):
    import time
    import tracemalloc

    # 极端嵌套后缀退化串：大量 "a"~"a"*200 与 "ab" 模式，击穿无 fail 链最优传递的暴力 AC/正则实现
    text = ("a" * 50 + "b") * 700
    patterns = [("a" * i, i % 17 - 3, i & 1) for i in range(1, 201)]
    patterns += [("a" * i + "b", i + 5, (i + 1) & 1) for i in range(1, 120)]

    t0 = time.perf_counter()
    ans = func(text, patterns)
    dt = time.perf_counter() - t0
    assert isinstance(ans, int) and ans > 0
    assert dt < 0.5, f"耗时过长: {dt:.3f}s"

    text_m = ("a" * 50 + "b") * 120
    tracemalloc.start()
    try:
        ans2 = func(text_m, patterns)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert isinstance(ans2, int) and ans2 > 0
    assert peak < 24 * 1024 * 1024, f"峰值内存超标: {peak / (1024 * 1024):.1f}MB"
''',
)


# ============================================================================
# ALG_08 (Extreme): 三态异斥与度数反演树规划
# ============================================================================
add(
    id="ALG_08",
    title="三态异斥与度数反演树规划",
    entry_point="max_tree_beacon_value",
    prompt=r'''请实现函数：

def max_tree_beacon_value(
    n: int,
    edges: list[tuple[int, int]],
    vals: list[int],
    bonus: int,
) -> int:

给定一棵包含 n 个节点（编号 0 ~ n-1，n >= 1）的无向无根树 edges（恰有 n-1 条边），每个节点 u 有整数基础能量 vals[u]（可正、零、负），另有非负整数参数 bonus >= 0。

你需要为每个节点分配三种状态之一：0（休眠）、1（红塔）、2（蓝塔），在满足全部约束的前提下最大化总得分。

请严格遵守以下全部反直觉规约：
1. 节点自身计分与度数奇偶反演：
   设 deg[u] 为节点 u 在整棵树中的度数（相邻边数）：
   - 状态 0（休眠）：节点自身得 0 分；
   - 状态 1（红塔）：若 deg[u] 为偶数（含 0），得 +vals[u]；若 deg[u] 为奇数，发生符号反演，得 -vals[u]！
   - 状态 2（蓝塔）：无论度数奇偶，均得 2 * vals[u]。
2. 反直觉邻边排斥与同色奖惩（与常规图着色相反）：
   对树上的每一条无向边 (u, v)：
   - 严禁“红-蓝”相邻（即一端为 1、另一端为 2 的组合严格非法！）；
   - 允许“红-红”相邻，且每存在一条红-红相邻边，总分额外 +bonus；
   - 允许“蓝-蓝”相邻，且每存在一条蓝-蓝相邻边，总分额外 -bonus；
   - 休眠节点（0）与任意颜色相邻均不产生边奖惩。
3. 局部拓扑耦合约束：
   - 蓝塔供能约束：每一个蓝塔（状态 2）在树中必须至少与 1 个休眠节点（状态 0）直接相邻！（特别地，当 n == 1 时唯一节点没有邻居，故不可设为蓝塔。）
   - 休眠过载约束：每一个休眠节点（状态 0）的所有直接邻居中，最多只能有 1 个红塔（状态 1）！（注意：全树所有节点均选休眠 0 始终是合法解，得分 0，故一定存在合法解。）

输入输出约束：
- 1 <= n <= 60_000，|vals[u]| <= 10^9，0 <= bonus <= 10^9；
- 注意树可能退化为深度 60_000 的单链，必须使用非递归（如逆 BFS 序）的 5 态树形 DP 在 O(N) 内完成。

示例：
1. n=2, edges=[(0,1)], vals=[10, 10], bonus=5：
   两节点度数均为 1(奇)，选红塔单点各得 -10。最优解：一休眠一蓝塔 -> 0 + 2*10 = 20！
2. n=3 链 0-1-2, vals=[10, -5, 10], bonus=10：
   度数 deg=[1, 2, 1]。选 (2, 0, 2)（两端蓝塔、中间休眠）：两蓝塔均紧邻休眠合法，得 20 + 0 + 20 = 40！
3. n=3 链 0-1-2, vals=[-10, 10, -10], bonus=5：
   度数 deg=[1, 2, 1]，三点全选红塔分别得 +10, +10, +10，加上两条红-红边 +10，共 40；若 1 选休眠则最多只能带 1 个红塔邻居（受休眠过载约束限制）！''',
    reference_solution=r'''def max_tree_beacon_value(
    n: int,
    edges: list[tuple[int, int]],
    vals: list[int],
    bonus: int,
) -> int:
    if n <= 0:
        return 0
    if n == 1:
        # deg[0] == 0(偶)，不能选蓝塔，可选休眠(0)或红塔(vals[0])
        return vals[0] if vals[0] > 0 else 0

    adj: list[list[int]] = [[] for _ in range(n)]
    for u, v in edges:
        adj[u].append(v)
        adj[v].append(u)

    # 非递归 BFS 构建父子关系与拓扑序（避免深度 60000 链爆栈）
    parent = [-1] * n
    parent[0] = -2  # 标记根已访问
    order = [0]
    head = 0
    while head < len(order):
        u = order[head]
        head += 1
        pu = parent[u]
        for v in adj[u]:
            if v != pu:
                parent[v] = u
                order.append(v)

    NEG_INF = -10**30
    # 5 个状态：
    # dp_r[u]:  u 为红塔 (1)
    # dp_z0[u]: u 为休眠 (0)，且子树内有 0 个红塔孩子
    # dp_z1[u]: u 为休眠 (0)，且子树内恰有 1 个红塔孩子
    # dp_b0[u]: u 为蓝塔 (2)，且子树内尚无休眠孩子（必须靠父节点为休眠来满足）
    # dp_b1[u]: u 为蓝塔 (2)，且子树内已有至少 1 个休眠孩子（已满足）
    dp_r = [0] * n
    dp_z0 = [0] * n
    dp_z1 = [NEG_INF] * n
    dp_b0 = [0] * n
    dp_b1 = [NEG_INF] * n

    for u in range(n):
        vu = vals[u]
        dp_r[u] = (-vu) if (len(adj[u]) & 1) else vu
        dp_b0[u] = vu << 1

    # 自底向上（逆 BFS 序）将子节点合并到父节点
    for idx in range(n - 1, 0, -1):
        c = order[idx]
        u = parent[c]

        cr = dp_r[c]
        cz0 = dp_z0[c]
        cz1 = dp_z1[c]
        cb0 = dp_b0[c]
        cb1 = dp_b1[c]

        # 1) u 是红塔：孩子可为红塔(+bonus) 或 z0（孩子加上红塔父后恰有 1 个红塔邻居）
        ur_add = cr + bonus
        if cz0 > ur_add:
            ur_add = cz0
        if dp_r[u] > NEG_INF and ur_add > NEG_INF:
            dp_r[u] += ur_add
        else:
            dp_r[u] = NEG_INF

        # 2) u 是休眠：孩子非红塔可取 z0, z1, b0, b1（b0 被 u 救活）
        best_non_r = cz0
        if cz1 > best_non_r:
            best_non_r = cz1
        if cb0 > best_non_r:
            best_non_r = cb0
        if cb1 > best_non_r:
            best_non_r = cb1

        uz0 = dp_z0[u]
        uz1 = dp_z1[u]
        new_z0 = (uz0 + best_non_r) if (uz0 > NEG_INF and best_non_r > NEG_INF) else NEG_INF
        cand1 = (uz1 + best_non_r) if (uz1 > NEG_INF and best_non_r > NEG_INF) else NEG_INF
        cand2 = (uz0 + cr) if (uz0 > NEG_INF and cr > NEG_INF) else NEG_INF
        dp_z0[u] = new_z0
        dp_z1[u] = cand1 if cand1 > cand2 else cand2

        # 3) u 是蓝塔：孩子可为休眠(z0/z1，满足 u 的休眠需求) 或 已满足蓝塔 b1(-bonus)
        best_z = cz0 if cz0 > cz1 else cz1
        cb1_edge = (cb1 - bonus) if cb1 > NEG_INF else NEG_INF
        best_for_b1 = best_z if best_z > cb1_edge else cb1_edge

        ub0 = dp_b0[u]
        ub1 = dp_b1[u]
        new_b0 = (ub0 + cb1_edge) if (ub0 > NEG_INF and cb1_edge > NEG_INF) else NEG_INF
        b1_c1 = (ub1 + best_for_b1) if (ub1 > NEG_INF and best_for_b1 > NEG_INF) else NEG_INF
        b1_c2 = (ub0 + best_z) if (ub0 > NEG_INF and best_z > NEG_INF) else NEG_INF
        dp_b0[u] = new_b0
        dp_b1[u] = b1_c1 if b1_c1 > b1_c2 else b1_c2

    # 根 0 无父节点，dp_b0[0] 不合法，取其余 4 态最大值
    ans = dp_r[0]
    if dp_z0[0] > ans:
        ans = dp_z0[0]
    if dp_z1[0] > ans:
        ans = dp_z1[0]
    if dp_b1[0] > ans:
        ans = dp_b1[0]
    return ans
''',
    test_code=r'''def run_basic_tests(func):
    assert func(2, [(0, 1)], [10, 10], 5) == 20
    assert func(3, [(0, 1), (1, 2)], [10, -5, 10], 10) == 40
    assert func(3, [(0, 1), (1, 2)], [-10, 10, -10], 5) == 40
    # 休眠节点最多邻接 1 个红塔：星形树中心 0 选休眠时，3 个叶子最多只能 1 个红塔
    # vals=[0, -10, -10, -10]，叶子度 1(奇) 红塔各得 +10，蓝塔各得 -20；中心选休眠最多得 10，中心选红塔(度3奇得0)带3红塔叶子得 30+3*bonus
    assert func(4, [(0, 1), (0, 2), (0, 3)], [0, -10, -10, -10], 2) == 36


def run_edge_tests(func):
    # 单点不可选蓝塔：vals=[5] 选红塔得 5；vals=[-5] 选休眠得 0
    assert func(1, [], [5], 100) == 5
    assert func(1, [], [-5], 100) == 0
    # 两点均极负且 bonus 极大：全休眠保底 0
    assert func(2, [(0, 1)], [-100, -100], 0) == 200  # 别忘度数 1(奇) 红塔反演成 +100!
    assert func(3, [(0, 1), (1, 2)], [100, -100, 100], 0) == 400


def run_perf_test(func):
    import random
    import time
    import tracemalloc

    rng = random.Random(202608)
    n = 50000
    # 极端深链（深度 50000）直接击穿任何递归树形 DP
    edges = [(i, i + 1) for i in range(n - 1)]
    vals = [rng.randint(-1000, 1000) for _ in range(n)]

    t0 = time.perf_counter()
    ans = func(n, edges, vals, 15)
    dt = time.perf_counter() - t0
    assert isinstance(ans, int) and ans >= 0
    assert dt < 0.5, f"耗时过长: {dt:.3f}s"

    n2 = 10000
    tracemalloc.start()
    try:
        ans2 = func(n2, edges[:n2 - 1], vals[:n2], 15)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert isinstance(ans2, int) and ans2 >= 0
    assert peak < 24 * 1024 * 1024, f"峰值内存超标: {peak / (1024 * 1024):.1f}MB"
''',
)


# ============================================================================
# ALG_09 (Extreme): 偶极惩罚与字典序开关网络
# ============================================================================
add(
    id="ALG_09",
    title="偶极惩罚与字典序开关网络",
    entry_point="solve_switch_network",
    prompt=r'''请实现函数：

def solve_switch_network(
    n: int,
    costs: list[tuple[int, int]],
    constraints: list[tuple],
    comp_penalty: int,
    require_odd_total: bool,
) -> tuple[int, list[int]] | None:

有 n 个二进制开关（编号 0 ~ n-1），每个开关需赋值 x[i] ∈ {0, 1}。将开关 i 设为 0 的基础代价为 costs[i][0]，设为 1 的基础代价为 costs[i][1]（代价可正、零、负）。

约束列表 constraints 中每条约束为以下四种元组之一：
1. ("EQ", u, v)：要求 x[u] == x[v]；
2. ("NEQ", u, v)：要求 x[u] != x[v]；
3. ("FIX", u, val)：强制要求 x[u] == val（val ∈ {0, 1}）；
4. ("PARITY_LOCK", u, v)（反直觉规则 1）：要求 x[u] ^ x[v] == (u ^ v) & 1，即当节点编号 u 与 v 奇偶性相同时必须同值（x[u] == x[v]），编号奇偶性不同时必须反值（x[u] != x[v]）。

在所有满足全部约束的赋值方案中，还必须遵守以下反直觉规则：
5. 连通分量偶极惩罚（反直觉规则 2）：
   仅考虑由双目约束（EQ、NEQ、PARITY_LOCK，不含单点 FIX）在无向意义下将 0 ~ n-1 划分出的各个连通分量（每个无双目约束的孤立开关自成大小为 1 的分量）。
   对于任意一个连通分量 C，设其节点数为 |C|、该分量内被赋值为 1 的开关个数为 cnt1(C)：
   - 若 |C| >= 2 且 cnt1(C) 为奇数，则总代价额外加上 comp_penalty（comp_penalty 可正、零、负）；
   - 若 |C| == 1 或 cnt1(C) 为偶数，不收取该惩罚。
6. 全局总 1 个数奇偶锁定（反直觉规则 3）：
   统计全部 n 个开关中取值为 1 的总个数 total_ones = sum(x)：
   - 若 require_odd_total 为 True，则必须满足 total_ones % 2 == 1；
   - 若 require_odd_total 为 False，则必须满足 total_ones % 2 == 0。
7. 最优目标与字典序打破平局：
   在满足全部约束和全局奇偶锁定的所有合法方案中，找到总代价最小的方案，返回 (min_total_cost, assignment)。若存在多个总代价相同的最优方案，必须返回字典序最小的 assignment（按 x[0], x[1], ..., x[n-1] 依次比较，0 小于 1）。若不存在任何合法方案，返回 None。
   （当 n == 0 时：若 require_odd_total 为 False 返回 (0, [])，为 True 返回 None。）

输入输出约束：
- 0 <= n <= 50_000，len(constraints) <= 100_000，|costs[i][j]| <= 10^9，|comp_penalty| <= 10^9；
- 需达到 O(N + M) 时间复杂度（如非递归二染色 + 按分量最小节点编号排序的后缀 2 态 DP + 贪心字典序还原），暴力枚举分量组合 2^K 会指数爆炸。

示例：
1. n=2, costs=[(0, 5), (0, 5)], constraints=[("PARITY_LOCK", 0, 1)], comp_penalty=10, require_odd_total=True:
   0 与 1 奇偶不同故 x[0] != x[1]，分量大小 2 且必有 1 个 1(奇) 触发惩罚 +10。
   方案 [0,1] 与 [1,0] 代价同为 0 + 5 + 10 = 15，取字典序最小 -> (15, [0, 1])。
2. n=2, costs=[(1, 2), (1, 2)], constraints=[], comp_penalty=100, require_odd_total=True:
   两个孤立分量（|C|=1 不触发惩罚），需总 1 为奇：方案 [0,1] 与 [1,0] 代价均为 3，取字典序最小 -> (3, [0, 1])。
3. n=2, costs=[(0, 0), (0, 0)], constraints=[("EQ", 0, 1)], comp_penalty=0, require_odd_total=True -> None（两开关必同值，总 1 只能为 0 或 2，无法为奇）。''',
    reference_solution=r'''def solve_switch_network(
    n: int,
    costs: list[tuple[int, int]],
    constraints: list[tuple],
    comp_penalty: int,
    require_odd_total: bool,
) -> tuple[int, list[int]] | None:
    target_par = 1 if require_odd_total else 0
    if n == 0:
        return (0, []) if target_par == 0 else None

    fixed = [-1] * n
    adj: list[list[tuple[int, int]]] = [[] for _ in range(n)]

    for rule in constraints:
        kind = rule[0]
        if kind == "FIX":
            _, u, val = rule
            val = int(val)
            if fixed[u] != -1 and fixed[u] != val:
                return None
            fixed[u] = val
        else:
            _, u, v = rule
            if kind == "EQ":
                diff = 0
            elif kind == "NEQ":
                diff = 1
            elif kind == "PARITY_LOCK":
                diff = (u ^ v) & 1
            else:
                raise ValueError(f"未知约束类型: {kind!r}")
            if u == v:
                if diff == 1:
                    return None
            else:
                adj[u].append((v, diff))
                adj[v].append((u, diff))

    # 非递归 BFS 按节点编号 0..n-1 顺序发现连通分量
    # 天然保证各连通分量按“分量内最小节点编号”严格升序排列！
    rel = [-1] * n  # 相对该分量代表元(最小编号节点)的异或差值 (0 或 1)
    comps: list[list[int]] = []
    # 每个分量两种取向 (代表元=0, 代表元=1) 的 (cost, parity_of_ones)
    INF = 10**30
    comp_opt0: list[tuple[int, int]] = []
    comp_opt1: list[tuple[int, int]] = []

    for start in range(n):
        if rel[start] != -1:
            continue
        rel[start] = 0
        nodes = [start]
        head = 0
        while head < len(nodes):
            u = nodes[head]
            head += 1
            ru = rel[u]
            for v, diff in adj[u]:
                want = ru ^ diff
                if rel[v] == -1:
                    rel[v] = want
                    nodes.append(v)
                elif rel[v] != want:
                    return None

        ok0 = True
        ok1 = True
        c0 = 0
        c1 = 0
        ones0 = 0
        ones1 = 0
        for u in nodes:
            ru = rel[u]
            fu = fixed[u]
            v0 = ru
            v1 = ru ^ 1
            if fu != -1:
                if fu != v0:
                    ok0 = False
                if fu != v1:
                    ok1 = False
            cu0, cu1 = costs[u]
            if v0 == 0:
                c0 += cu0
                c1 += cu1
                ones1 += 1
            else:
                c0 += cu1
                c1 += cu0
                ones0 += 1

        if not ok0 and not ok1:
            return None

        if len(nodes) >= 2:
            if ones0 & 1:
                c0 += comp_penalty
            if ones1 & 1:
                c1 += comp_penalty

        comps.append(nodes)
        comp_opt0.append((c0 if ok0 else INF, ones0 & 1))
        comp_opt1.append((c1 if ok1 else INF, ones1 & 1))

    # 后缀 2 态 DP：suf0[k], suf1[k] 表示处理第 k..K-1 个分量凑出总奇偶 0/1 的最小后缀代价
    k_cnt = len(comps)
    suf0 = [INF] * (k_cnt + 1)
    suf1 = [INF] * (k_cnt + 1)
    suf0[k_cnt] = 0

    for i in range(k_cnt - 1, -1, -1):
        c0, p0 = comp_opt0[i]
        c1, p1 = comp_opt1[i]
        n0 = suf0[i + 1]
        n1 = suf1[i + 1]

        # 目标总奇偶 0
        best0 = INF
        if c0 < INF:
            nxt = n0 if p0 == 0 else n1
            if nxt < INF and c0 + nxt < best0:
                best0 = c0 + nxt
        if c1 < INF:
            nxt = n0 if p1 == 0 else n1
            if nxt < INF and c1 + nxt < best0:
                best0 = c1 + nxt
        suf0[i] = best0

        # 目标总奇偶 1
        best1 = INF
        if c0 < INF:
            nxt = n1 if p0 == 0 else n0
            if nxt < INF and c0 + nxt < best1:
                best1 = c0 + nxt
        if c1 < INF:
            nxt = n1 if p1 == 0 else n0
            if nxt < INF and c1 + nxt < best1:
                best1 = c1 + nxt
        suf1[i] = best1

    min_cost = suf1[0] if target_par else suf0[0]
    if min_cost >= INF:
        return None

    # 贪心还原字典序最小解：由于分量按最小编号升序，能令代表元=0 且保持总代价最优必选 0
    ans = [0] * n
    need = target_par
    for i in range(k_cnt):
        c0, p0 = comp_opt0[i]
        c1, p1 = comp_opt1[i]
        cur_best = suf1[i] if need else suf0[i]

        nxt_for_0 = suf1[i + 1] if (need ^ p0) else suf0[i + 1]
        if c0 < INF and nxt_for_0 < INF and c0 + nxt_for_0 == cur_best:
            flip = 0
            need ^= p0
        else:
            flip = 1
            need ^= p1

        for u in comps[i]:
            ans[u] = rel[u] ^ flip

    return min_cost, ans
''',
    test_code=r'''def run_basic_tests(func):
    assert func(2, [(0, 5), (0, 5)], [("PARITY_LOCK", 0, 1)], 10, True) == (15, [0, 1])
    assert func(2, [(1, 2), (1, 2)], [], 100, True) == (3, [0, 1])
    # 负 comp_penalty 激励大小 >= 2 的分量选择奇数个 1，且验证字典序
    # 分量 {0,2} EQ（0 和 2 同偶，PARITY_LOCK 等价于 EQ），分量 {1} 孤立
    # 令 {0,2} 取 00(0个1,罚0) 或 11(2个1,罚0)，均不触发奇数罚；改用 NEQ 让 {0,2} 有 1 个 1 吃 -50 奖励
    res = func(3, [(5, 5), (2, 10), (5, 5)], [("NEQ", 0, 2)], -50, False)
    # {0,2} 必有 1 个 1(代价 10-50=-40)，为让总 1 为偶，{1} 必须取 1(代价 10)，总代价 -30；字典序最小 [0,1,1]
    assert res == (-30, [0, 1, 1])


def run_edge_tests(func):
    assert func(0, [], [], 10, False) == (0, [])
    assert func(0, [], [], 10, True) is None
    assert func(2, [(0, 0), (0, 0)], [("EQ", 0, 1)], 0, True) is None
    # 自环 NEQ 矛盾；矛盾 FIX 检验
    assert func(1, [(1, 2)], [("NEQ", 0, 0)], 0, False) is None
    assert func(2, [(1, 1), (1, 1)], [("FIX", 0, 0), ("FIX", 1, 1), ("PARITY_LOCK", 0, 1)], 5, True) == (7, [0, 1])
    assert func(2, [(1, 1), (1, 1)], [("FIX", 0, 0), ("FIX", 1, 0), ("PARITY_LOCK", 0, 1)], 5, False) is None


def run_perf_test(func):
    import random
    import time
    import tracemalloc

    rng = random.Random(202609)
    n = 40000
    costs = [(rng.randint(-500, 500), rng.randint(-500, 500)) for _ in range(n)]
    # 构造上万个独立小连通分量（暴力 2^K 绝无可能）加一条 5000 节点长链（击穿递归 DFS）
    constraints = []
    for i in range(4999):
        constraints.append(("PARITY_LOCK" if (i & 1) else "NEQ", i, i + 1))
    for base in range(5000, n - 3, 3):
        constraints.append(("EQ", base, base + 1))
        constraints.append(("PARITY_LOCK", base + 1, base + 2))

    t0 = time.perf_counter()
    res = func(n, costs, constraints, 37, True)
    dt = time.perf_counter() - t0
    assert res is not None
    total_cost, assign = res
    assert len(assign) == n and (sum(assign) & 1) == 1
    assert dt < 0.5, f"耗时过长: {dt:.3f}s"

    n2 = 8000
    c2 = [("EQ", i, i + 1) for i in range(0, n2 - 2, 2)]
    tracemalloc.start()
    try:
        res2 = func(n2, costs[:n2], c2, 37, False)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert res2 is not None and len(res2[1]) == n2
    assert peak < 24 * 1024 * 1024, f"峰值内存超标: {peak / (1024 * 1024):.1f}MB"
''',
)


# ============================================================================
# ALG_10 (Extreme): 极值定位与奇偶加权子段和
# ============================================================================
add(
    id="ALG_10",
    title="极值定位与奇偶加权子段和",
    entry_point="sum_weird_subarray_scores",
    prompt=r'''请实现函数：

def sum_weird_subarray_scores(nums: list[int]) -> int:

给定整数数组 nums（长度 n，元素可正、零、负），计算 nums 所有连续非空子数组 nums[l..r]（0 <= l <= r < n）的“反直觉极值定位得分”之和，并将最终总和对 MOD = 1_000_000_007 取模（返回 [0, MOD - 1] 之间的非负整数）。

对于每一个子数组 nums[l..r]，记长度 L = r - l + 1，最大值 M = max(nums[l..r])，最小值 m = min(nums[l..r])，并定义：
- p 为最大值 M 在子数组 nums[l..r] 中**第一次（最靠左）**出现的下标（l <= p <= r）；
- q 为最小值 m 在子数组 nums[l..r] 中**最后一次（最靠右）**出现的下标（l <= q <= r）；
- 右端点权重系数 coeff(r)：若 r 为奇数则 coeff(r) = 2；若 r 为偶数则 coeff(r) = -1。

该子数组的得分严格按以下反直觉规约定义：
1. 单元素豁免：若 L == 1（即 l == r），得分为 0；
2. 偶长减权、奇长加权：
   - 若 L >= 2 且 L 为偶数：得分 = coeff(r) * (M * (p - l + 1) - m * (r - q + 1))；
   - 若 L >= 2 且 L 为奇数：得分 = coeff(r) * (M * (p - l + 1) + m * (r - q + 1))。
3. 空数组返回 0。

输入输出约束：
- len(nums) <= 100_000，|nums[i]| <= 10^9；
- 需达到 O(N) 时间复杂度（如不对称单调栈结合左右端点奇偶分离与等差数列求和），暴力 O(N^2) 将彻底超时。

示例：
1. nums = [3, 1, 3]：
   - [0,1] (3,1): L=2(偶), r=1(奇, coeff=2), M=3 首次在 p=0, m=1 末次在 q=1 -> 2 * (3*1 - 1*1) = 4；
   - [1,2] (1,3): L=2(偶), r=2(偶, coeff=-1), M=3 首次在 p=2, m=1 末次在 q=1 -> -1 * (3*2 - 1*2) = -4；
   - [0,2] (3,1,3): L=3(奇), r=2(偶, coeff=-1), M=3 首次在 p=0, m=1 末次在 q=1 -> -1 * (3*1 + 1*2) = -5；
   - 单元素全为 0；总和 = 4 - 4 - 5 = -5，对 1_000_000_007 取模得 1_000_000_002。
2. nums = [5, 5]：
   - [0,1]: L=2(偶), r=1(coeff=2), M=5 首次在 p=0(p-l+1=1), m=5 末次在 q=1(r-q+1=1) -> 2 * (5 - 5) = 0；结果 0。
3. nums = [] 或 [42] -> 0。''',
    reference_solution=r'''def sum_weird_subarray_scores(nums: list[int]) -> int:
    MOD = 1_000_000_007
    n = len(nums)
    if n <= 1:
        return 0

    # 1. 最大值“首次出现”支配区间：
    #    左边界 L_max[i] = 左边第一个 >= nums[i] 的位置 + 1
    #    右边界 R_max[i] = 右边第一个 >  nums[i] 的位置 - 1
    left_max = [0] * n
    right_max = [n - 1] * n
    st: list[int] = []
    for i, x in enumerate(nums):
        while st and nums[st[-1]] < x:
            right_max[st.pop()] = i - 1
        left_max[i] = (st[-1] + 1) if st else 0
        st.append(i)

    # 2. 最小值“最后一次出现”支配区间：
    #    左边界 L_min[i] = 左边第一个 <  nums[i] 的位置 + 1
    #    右边界 R_min[i] = 右边第一个 <= nums[i] 的位置 - 1
    left_min = [0] * n
    right_min = [n - 1] * n
    st.clear()
    for i, x in enumerate(nums):
        while st and nums[st[-1]] >= x:
            right_min[st.pop()] = i - 1
        left_min[i] = (st[-1] + 1) if st else 0
        st.append(i)

    total = 0

    for i, x in enumerate(nums):
        # --- 最大值项：nums[i] * sum_{l=L..i}(i-l+1) * sum_{r=i..R}(coeff(r)) ---
        lm = left_max[i]
        rm = right_max[i]
        cl = i - lm + 1
        sum_l_weight = (cl * (cl + 1)) >> 1

        # 统计 [i, rm] 中奇数与偶数个数
        odd_r = ((rm + 1) >> 1) - (i >> 1)
        cnt_r = rm - i + 1
        even_r = cnt_r - odd_r
        sum_coeff_r = (odd_r << 1) - even_r

        total = (total + x * sum_l_weight * sum_coeff_r) % MOD

        # --- 最小值项：nums[i] * (odd_l - even_l) * (2 * S_odd_r + S_even_r) ---
        ln = left_min[i]
        rn = right_min[i]
        odd_l = ((i + 1) >> 1) - (ln >> 1)
        even_l = (i - ln + 1) - odd_l
        diff_l = odd_l - even_l
        if diff_l:
            # 将 r 写成 r = i + t，t ∈ [0, rn - i]，需分别求 r 为偶与 r 为奇时的 sum(t + 1)
            # 当 t 为偶数时，t+1 = 1, 3, 5, ... 共 k_e 个，和为 k_e * k_e
            # 当 t 为奇数时，t+1 = 2, 4, 6, ... 共 k_o 个，和为 k_o * (k_o + 1)
            span = rn - i + 1
            k_even_t = (span + 1) >> 1
            k_odd_t = span >> 1
            sum_even_t = k_even_t * k_even_t
            sum_odd_t = k_odd_t * (k_odd_t + 1)
            if i & 1:
                # i 为奇 -> t 偶时 r 奇，t 奇时 r 偶
                s_odd_r = sum_even_t
                s_even_r = sum_odd_t
            else:
                # i 为偶 -> t 偶时 r 偶，t 奇时 r 奇
                s_even_r = sum_even_t
                s_odd_r = sum_odd_t
            total = (total + x * diff_l * ((s_odd_r << 1) + s_even_r)) % MOD

        # --- 减去单元素子数组 [i, i] 的虚假贡献：2 * coeff(i) * nums[i] ---
        coeff_i = 2 if (i & 1) else -1
        total = (total - 2 * coeff_i * x) % MOD

    return total % MOD
''',
    test_code=r'''def run_basic_tests(func):
    MOD = 1_000_000_007
    assert func([3, 1, 3]) == (-5) % MOD
    assert func([5, 5]) == 0
    # [2, -1, 4, 2] 逐子段手算与暴力一致
    assert func([2, -1, 4, 2]) == 30


def run_edge_tests(func):
    MOD = 1_000_000_007
    assert func([]) == 0
    assert func([999999999]) == 0
    # 全相等长度为 3：L=2 贡献均为 0，L=3(r=2: coeff=-1, p=0 -> 1, q=2 -> 1) 得 -1*(7+7) = -14
    assert func([7, 7, 7]) == (-14) % MOD
    # 极大负数溢出与取模
    assert func([-10**9, 10**9]) == (2 * (10**9 * 2 - (-10**9) * 2)) % MOD


def run_perf_test(func):
    import random
    import time
    import tracemalloc

    rng = random.Random(202610)
    n = 80000
    nums = [rng.randint(-10**9, 10**9) for _ in range(n)]

    t0 = time.perf_counter()
    ans = func(nums)
    dt = time.perf_counter() - t0
    assert isinstance(ans, int) and 0 <= ans < 1_000_000_007
    assert dt < 0.5, f"耗时过长: {dt:.3f}s"

    nums_m = nums[:10000]
    tracemalloc.start()
    try:
        ans2 = func(nums_m)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert isinstance(ans2, int) and 0 <= ans2 < 1_000_000_007
    assert peak < 24 * 1024 * 1024, f"峰值内存超标: {peak / (1024 * 1024):.1f}MB"
''',
)

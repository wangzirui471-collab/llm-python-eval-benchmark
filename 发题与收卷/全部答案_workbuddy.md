# 全部答案（WorkBuddy · 40 题）

> 每题代码块为可直接运行的纯 Python 实现，严格遵循题面对应函数签名。
> 作答仅依据 `题目/<题号>.txt` 题面完成，未参考数据集中的参考解与测试用例。
> 与 `全部题目.md` 章节一一对应，便于逐题对照。

## ALG_01　冷却与奇偶反转区间调度（算法推理 · 困难（Hard））

```python
def schedule_cooling_jobs(jobs: list[tuple[int, int, int, int]]) -> int:
    items = [j for j in jobs if j[0] < j[1]]
    n = len(items)
    if n == 0:
        return 0
    items.sort(key=lambda x: x[0])

    # 每个任务的“释放时间”：下一个任务允许的最小起始时刻
    rel = [0] * n
    for i, (s, e, w, t) in enumerate(items):
        if t % 2 == 0:
            rel[i] = e + (e - s)
        else:
            r1 = s + 1
            r2 = e - 1
            rel[i] = r1 if r1 > r2 else r2

    coords = sorted(set(rel) | set(x[0] for x in items))
    pos = {v: i + 1 for i, v in enumerate(coords)}
    m = len(coords)

    NEG = float("-inf")
    bit_odd = [NEG] * (m + 1)   # 以奇数位结尾的最优值，按释放时间索引
    bit_even = [NEG] * (m + 1)  # 以偶数位结尾的最优值

    def upd(tree, i, val):
        while i <= m:
            if tree[i] < val:
                tree[i] = val
            i += i & -i

    def qry(tree, i):
        res = NEG
        while i > 0:
            if tree[i] > res:
                res = tree[i]
            i -= i & -i
        return res

    best = 0
    for i, (s, e, w, t) in enumerate(items):
        q = pos[s]
        prev_even = qry(bit_even, q)
        prev_odd = qry(bit_odd, q)

        # 奇数位：可以直接作为第 1 个，也可以接在某个偶数位任务之后
        d_odd = w + (prev_even if prev_even > 0 else 0)
        if d_odd > best:
            best = d_odd

        p = pos[rel[i]]
        upd(bit_odd, p, d_odd)

        # 偶数位：必须紧跟在某个奇数位任务之后
        if prev_odd != NEG:
            gain = w // 2 if w >= 0 else -w
            d_even = gain + prev_odd
            if d_even > best:
                best = d_even
            upd(bit_even, p, d_even)

    return best
```

## ALG_02　周期计费与重置通行最短路（算法推理 · 困难（Hard））

```python
import heapq


def min_cost_toll_path(n: int, edges: list[tuple[int, int, int]], k: int) -> int:
    if n == 1:
        return 0

    adj = [[] for _ in range(n)]
    for u, v, w in edges:
        adj[u].append((v, w))

    P = k + 1
    INF = float("inf")
    size = n * 3 * P * 2
    dist = [INF] * size

    def sid(node, phase, passes, last):
        return (((node * 3 + phase) * P + passes) * 2) + last

    start = sid(0, 0, k, 0)
    dist[start] = 0
    pq = [(0, start)]
    target = n - 1

    while pq:
        d, s = heapq.heappop(pq)
        if d > dist[s]:
            continue
        last = s & 1
        t = s >> 1
        passes = t % P
        t //= P
        phase = t % 3
        node = t // 3

        if node == target and phase != 2:
            return d

        for v, w in adj[node]:
            # 不使用通行证
            if phase == 0:
                c = w
                np = 1
            elif phase == 1:
                c = 2 * w
                np = 2
            else:
                c = w // 2
                np = 0
            ns = sid(v, np, passes, 0)
            nd = d + c
            if nd < dist[ns]:
                dist[ns] = nd
                heapq.heappush(pq, (nd, ns))

            # 使用通行证
            if passes > 0 and last == 0 and (w % 2 == 1) and w >= 5:
                ns2 = sid(v, 0, passes - 1, 1)
                nd2 = d + 1
                if nd2 < dist[ns2]:
                    dist[ns2] = nd2
                    heapq.heappush(pq, (nd2, ns2))

    return -1
```

## ALG_03　带事务与审计的栈式解释器（算法推理 · 困难（Hard））

```python
import re

_IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_INT = re.compile(r"^[+-]?[0-9]+$")


def _trunc_div(a, b):
    q = abs(a) // abs(b)
    if (a < 0) != (b < 0):
        q = -q
    return q


def eval_stack_dsl(program: list[str]) -> tuple[list[int], dict[str, int], int]:
    tokens = []
    for raw in program:
        line = raw.strip()
        if not line or line.startswith("#"):
            tokens.append(None)
        else:
            tokens.append(line.split())

    # 结构预检：LOOP / END 必须严格配对（跳过循环体时也要保证）
    match_end = {}
    pending = []
    for i, parts in enumerate(tokens):
        if parts is None:
            continue
        head = parts[0]
        if head == "LOOP":
            pending.append(i)
        elif head == "END":
            if not pending:
                raise ValueError("多余的 END 指令")
            match_end[pending.pop()] = i
    if pending:
        raise ValueError("存在未配对的 LOOP 指令")

    stack = []
    regs = {}
    audit = 0
    frames = []       # 每层事务：[SAVE 时的栈长度, 撤销日志]
    loop_frames = []  # 循环控制：[LOOP 位置, 剩余次数]

    def pop():
        idx = len(stack) - 1
        val = stack.pop()
        if frames:
            frames[-1][1].append((0, idx, val))
        return val

    def set_reg(name, value):
        if frames:
            old = regs.get(name, None)
            frames[-1][1].append((1, name, old))
        regs[name] = value

    def read_reg(name):
        if name not in regs:
            return -1
        val = regs[name]
        set_reg(name, val - 1)
        return val

    n = len(tokens)
    pc = 0
    while pc < n:
        parts = tokens[pc]
        if parts is None:
            pc += 1
            continue
        head = parts[0]
        argc = len(parts) - 1

        if head == "PUSH":
            if argc != 1 or not _INT.match(parts[1]):
                raise ValueError("PUSH 参数错误")
            stack.append(int(parts[1]))
            pc += 1

        elif head == "ADD" or head == "SUB" or head == "MUL" or head == "DIV":
            if argc != 0:
                raise ValueError(head + " 不接受参数")
            if len(stack) < 2:
                raise ValueError(head + " 执行时栈内元素不足")
            b = pop()
            a = pop()
            if head == "ADD":
                stack.append(a + b)
            elif head == "MUL":
                stack.append(a * b)
            elif head == "SUB":
                if a % 2 != 0 and b % 2 != 0:
                    stack.append(b - a)
                else:
                    stack.append(a - b)
            else:
                if b == 0:
                    stack.append(a)
                    stack.append(0)
                else:
                    stack.append(_trunc_div(a, b))
            pc += 1

        elif head == "STORE":
            if argc != 1 or not _IDENT.match(parts[1]):
                raise ValueError("STORE 参数错误")
            if not stack:
                raise ValueError("STORE 执行时栈内元素不足")
            set_reg(parts[1], pop())
            pc += 1

        elif head == "LOAD":
            if argc != 1 or not _IDENT.match(parts[1]):
                raise ValueError("LOAD 参数错误")
            stack.append(read_reg(parts[1]))
            pc += 1

        elif head == "SAVE":
            if argc != 0:
                raise ValueError("SAVE 不接受参数")
            frames.append([len(stack), []])
            pc += 1

        elif head == "ROLLBACK":
            if argc != 0:
                raise ValueError("ROLLBACK 不接受参数")
            if not frames:
                raise ValueError("没有未关闭的事务可回滚")
            base, undo = frames.pop()
            for entry in reversed(undo):
                if entry[0] == 0:
                    stack.insert(entry[1], entry[2])
                else:
                    if entry[2] is None:
                        regs.pop(entry[1], None)
                    else:
                        regs[entry[1]] = entry[2]
            del stack[base:]
            pc += 1

        elif head == "COMMIT":
            if argc != 0:
                raise ValueError("COMMIT 不接受参数")
            if not frames:
                raise ValueError("没有未关闭的事务可提交")
            _base, undo = frames.pop()
            if frames:
                frames[-1][1].extend(undo)
            if stack:
                top = pop()
                if top % 2 != 0:
                    audit += top
                else:
                    audit -= top
            pc += 1

        elif head == "LOOP":
            if argc != 1:
                raise ValueError("LOOP 参数错误")
            arg = parts[1]
            if _INT.match(arg):
                count = int(arg)
            elif _IDENT.match(arg):
                count = read_reg(arg)
            else:
                raise ValueError("LOOP 参数错误")
            if count <= 0:
                pc = match_end[pc] + 1
            else:
                loop_frames.append([pc, count])
                pc += 1

        elif head == "END":
            if argc != 0:
                raise ValueError("END 不接受参数")
            if not loop_frames:
                raise ValueError("多余的 END 指令")
            lp, rem = loop_frames[-1]
            rem -= 1
            if rem > 0:
                loop_frames[-1][1] = rem
                pc = lp + 1
            else:
                loop_frames.pop()
                pc += 1

        else:
            raise ValueError("未知指令：" + head)

    if frames:
        raise ValueError("程序结束时仍有未关闭的 SAVE 事务")

    return stack, regs, audit
```

## ALG_04　禁长与奇偶变号序列分段（算法推理 · 困难（Hard））

```python
from collections import deque


def min_partition_cost(nums: list[int], min_len: int, max_len: int, k: int) -> int | None:
    n = len(nums)
    if n == 0:
        return 0
    if min_len < 1 or max_len < min_len:
        return None

    INF = float("inf")
    pre = [0] * (n + 1)
    for i in range(n):
        pre[i + 1] = pre[i] + nums[i]

    dp0 = [INF] * (n + 1)   # 前缀划分后段数为偶数
    dp1 = [INF] * (n + 1)   # 前缀划分后段数为奇数
    dp0[0] = 0

    # 按 l mod 3 分组维护单调队列
    dqA = [deque() for _ in range(3)]
    dqB = [deque() for _ in range(3)]

    for r in range(1, n + 1):
        l_new = r - min_len
        if l_new >= 0:
            if dp0[l_new] != INF:
                val = dp0[l_new] - pre[l_new] - 2 * nums[l_new] - l_new * k
                d = dqA[l_new % 3]
                while d and d[-1][1] >= val:
                    d.pop()
                d.append((l_new, val))
            if dp1[l_new] != INF:
                val = dp1[l_new] + pre[l_new] - l_new * k
                d = dqB[l_new % 3]
                while d and d[-1][1] >= val:
                    d.pop()
                d.append((l_new, val))

        lo = r - max_len
        if lo < 0:
            lo = 0
        rc = r % 3
        base_odd = pre[r] + r * k
        base_even = -pre[r] + 2 * nums[r - 1] + r * k

        for c in range(3):
            if c == rc:
                continue
            d = dqA[c]
            while d and d[0][0] < lo:
                d.popleft()
            if d:
                cand = base_odd + d[0][1]
                if cand < dp1[r]:
                    dp1[r] = cand
            d = dqB[c]
            while d and d[0][0] < lo:
                d.popleft()
            if d:
                cand = base_even + d[0][1]
                if cand < dp0[r]:
                    dp0[r] = cand

    target = 1 - (n % 2)
    ans = dp1[n] if target == 1 else dp0[n]
    if ans == INF:
        return None
    return ans
```

## ALG_05　环区清算与跨区变税收益（算法推理 · 极难（Extreme））

```python
def max_cycle_tax_profit(
    n: int,
    edges: list[tuple[int, int, int]],
    node_bonus: list[int],
    start: int,
) -> int | None:
    if n <= 0:
        return None

    adj = [[] for _ in range(n)]
    for u, v, _t in edges:
        adj[u].append(v)

    # ---------- 非递归 Tarjan ----------
    index = [-1] * n
    low = [0] * n
    on_stack = bytearray(n)
    comp = [-1] * n
    scc_stack = []
    call_stack = []
    counter = 0
    ncomp = 0

    for root in range(n):
        if index[root] != -1:
            continue
        index[root] = low[root] = counter
        counter += 1
        scc_stack.append(root)
        on_stack[root] = 1
        call_stack.append((root, 0))
        while call_stack:
            v, ei = call_stack[-1]
            av = adj[v]
            if ei < len(av):
                call_stack[-1] = (v, ei + 1)
                w = av[ei]
                if index[w] == -1:
                    index[w] = low[w] = counter
                    counter += 1
                    scc_stack.append(w)
                    on_stack[w] = 1
                    call_stack.append((w, 0))
                elif on_stack[w]:
                    if index[w] < low[v]:
                        low[v] = index[w]
            else:
                call_stack.pop()
                if call_stack:
                    pv = call_stack[-1][0]
                    if low[v] < low[pv]:
                        low[pv] = low[v]
                if low[v] == index[v]:
                    while True:
                        w = scc_stack.pop()
                        on_stack[w] = 0
                        comp[w] = ncomp
                        if w == v:
                            break
                    ncomp += 1

    # ---------- 每个 SCC 的统计 ----------
    size = [0] * ncomp
    pos_sum = [0] * ncomp
    forced_neg = [0] * ncomp
    for u in range(n):
        c = comp[u]
        size[c] += 1
        b = node_bonus[u]
        if b > 0:
            pos_sum[c] += b
        elif b < 0 and u % 2 == 0:
            forced_neg[c] += b

    min_in_tax = [None] * ncomp
    for u, v, tax in edges:
        if comp[u] == comp[v]:
            c = comp[u]
            if min_in_tax[c] is None or tax < min_in_tax[c]:
                min_in_tax[c] = tax

    is_cycle = [False] * ncomp
    value = [0] * ncomp
    for c in range(ncomp):
        if size[c] >= 2 or min_in_tax[c] is not None:
            is_cycle[c] = True
            net = pos_sum[c] + forced_neg[c]
            t = min_in_tax[c]
            if t % 2 == 1:
                net -= t * size[c]
            else:
                net += t
            value[c] = net
    for u in range(n):
        c = comp[u]
        if not is_cycle[c]:
            value[c] = node_bonus[u]

    # ---------- 跨区边实际税费（每对 SCC 取最小） ----------
    cross = {}
    for u, v, tax in edges:
        a = comp[u]
        b = comp[v]
        if a == b:
            continue
        same_parity = (u % 2) == (v % 2)
        if is_cycle[a] and is_cycle[b]:
            eff = tax if same_parity else 2 * tax
        elif same_parity:
            eff = tax // 2
        else:
            eff = tax
        key = a * ncomp + b
        old = cross.get(key)
        if old is None or eff < old:
            cross[key] = eff

    out = [[] for _ in range(ncomp)]
    for key, eff in cross.items():
        a, b = divmod(key, ncomp)
        out[a].append((b, eff))

    # ---------- 缩点 DAG 上的最长路（Tarjan 编号为逆拓扑序） ----------
    best = [None] * ncomp
    s = comp[start]
    best[s] = value[s]
    for c in range(ncomp - 1, -1, -1):
        cur = best[c]
        if cur is None:
            continue
        for b, eff in out[c]:
            cand = cur - eff + value[b]
            if best[b] is None or cand > best[b]:
                best[b] = cand

    ans = None
    for c in range(ncomp):
        if best[c] is not None and not is_cycle[c]:
            if ans is None or best[c] > ans:
                ans = best[c]
    return ans
```

## ALG_06　湮灭异或与奇偶偏序计分（算法推理 · 极难（Extreme））

```python
from bisect import bisect_left, bisect_right


def solve_window_dominance(
    points: list[tuple[int, int, int]],
    queries: list[tuple[int, int, int]],
) -> list[int]:
    agg = {}
    for x, y, val in points:
        key = (x, y)
        cur = agg.get(key)
        if cur is None:
            agg[key] = [1, val]
        else:
            cur[0] += 1
            cur[1] ^= val

    surv = [(x, y, xr) for (x, y), (cnt, xr) in agg.items() if cnt & 1]

    ans = [0] * len(queries)
    if not surv:
        return ans

    ys = sorted({s[1] for s in surv})
    m = len(ys)
    ypos = {v: i + 1 for i, v in enumerate(ys)}

    by_parity = {0: [], 1: []}
    for x, y, eff in surv:
        by_parity[(x + y) & 1].append((x, y, eff))

    q0 = [i for i, q in enumerate(queries) if q[2] == 0]
    q1 = [i for i, q in enumerate(queries) if q[2] == 1]

    def sweep(group, qidx, mode):
        res = {}
        bit = [0] * (m + 1)

        def add(i, v):
            while i <= m:
                bit[i] += v
                i += i & -i

        def pre(i):
            s = 0
            while i > 0:
                s += bit[i]
                i -= i & -i
            return s

        arr = sorted(group)
        if mode == 0:
            order = sorted(qidx, key=lambda i: queries[i][0])
            p = 0
            for i in order:
                qx, qy, _ = queries[i]
                while p < len(arr) and arr[p][0] <= qx:
                    add(ypos[arr[p][1]], arr[p][2])
                    p += 1
                res[i] = pre(bisect_right(ys, qy))
        else:
            order = sorted(qidx, key=lambda i: -queries[i][0])
            p = len(arr) - 1
            for i in order:
                qx, qy, _ = queries[i]
                while p >= 0 and arr[p][0] >= qx:
                    add(ypos[arr[p][1]], arr[p][2])
                    p -= 1
                res[i] = pre(bisect_left(ys, qy))
        return res

    s0_m0 = sweep(by_parity[0], q0, 0)
    s1_m0 = sweep(by_parity[1], q0, 0)
    s0_m1 = sweep(by_parity[0], q1, 1)
    s1_m1 = sweep(by_parity[1], q1, 1)

    for i in q0:
        qp = (queries[i][0] + queries[i][1]) & 1
        if qp == 0:
            ans[i] = s0_m0[i] - s1_m0[i]
        else:
            ans[i] = s1_m0[i] - s0_m0[i]

    for i in q1:
        qp = (queries[i][0] + queries[i][1]) & 1
        if qp == 0:
            ans[i] = s0_m1[i] - s1_m1[i]
        else:
            ans[i] = s1_m1[i] - s0_m1[i]

    return ans
```

## ALG_07　阵营屏蔽多模式共振切分（算法推理 · 极难（Extreme））

```python
from collections import deque


def max_token_harvest(text: str, patterns: list[tuple[str, int, int]]) -> int:
    n = len(text)
    if n == 0 or not patterns:
        return 0

    # ---------- 合并重复模式：score 累加，flag 异或 ----------
    merged = {}
    for pat, score, flag in patterns:
        cur = merged.get(pat)
        if cur is None:
            merged[pat] = [score, flag]
        else:
            cur[0] += score
            cur[1] ^= flag

    # ---------- Aho-Corasick ----------
    trie = [{}]
    out0 = [None]
    out1 = [None]
    for pat, (score, flag) in merged.items():
        node = 0
        for ch in pat:
            nxt = trie[node].get(ch)
            if nxt is None:
                nxt = len(trie)
                trie.append({})
                out0.append(None)
                out1.append(None)
                trie[node][ch] = nxt
            node = nxt
        if flag == 0:
            out0[node] = (len(pat), score)
        else:
            out1[node] = (len(pat), score)

    size = len(trie)
    fail = [0] * size
    best0 = [None] * size
    best1 = [None] * size
    dq = deque()
    for ch, nxt in trie[0].items():
        fail[nxt] = 0
        dq.append(nxt)
    while dq:
        node = dq.popleft()
        f = fail[node]
        best0[node] = out0[node] if out0[node] is not None else best0[f]
        best1[node] = out1[node] if out1[node] is not None else best1[f]
        for ch, nxt in trie[node].items():
            fail[nxt] = trie[f].get(ch, 0)
            dq.append(nxt)

    # ---------- 线性前缀最值 DP ----------
    NEG = float("-inf")
    PM0 = [NEG] * n    # 以 0 号阵营结尾的前缀最大值
    PM1 = [NEG] * n    # 以 1 号阵营结尾的前缀最大值
    PM1L = [NEG] * n   # 以 1 号阵营且长度 >= 2 结尾的前缀最大值

    ans = 0
    node = 0
    for r in range(n):
        ch = text[r]
        while node and ch not in trie[node]:
            node = fail[node]
        node = trie[node].get(ch, 0)

        f0 = NEG
        f1 = NEG
        f1l = NEG

        for c, cand in ((0, best0[node]), (1, best1[node])):
            if cand is None:
                continue
            L, score = cand
            l = r - L + 1
            if l < 0:
                continue
            t_strict = r - L
            t_relax = l

            best = score  # 作为序列第 1 项

            same_pm = PM0 if c == 0 else PM1
            diff_pm = PM1 if c == 0 else PM0

            # 同阵营连击：-abs(score)
            prev = same_pm[t_strict] if t_strict >= 0 else NEG
            if c == 1 and L >= 2 and PM1L[t_relax] > prev:
                prev = PM1L[t_relax]
            if prev > NEG:
                v = -abs(score) + prev
                if v > best:
                    best = v

            # 异阵营交替：score * 2
            prev = diff_pm[t_strict] if t_strict >= 0 else NEG
            if c == 0 and L >= 2 and PM1L[t_relax] > prev:
                prev = PM1L[t_relax]
            if prev > NEG:
                v = score * 2 + prev
                if v > best:
                    best = v

            if l == 0 or r == n - 1:
                best -= 5

            if best > ans:
                ans = best

            if c == 0:
                f0 = best
            else:
                f1 = best
                if L >= 2:
                    f1l = best

        p0 = PM0[r - 1] if r > 0 else NEG
        PM0[r] = f0 if f0 > p0 else p0
        p1 = PM1[r - 1] if r > 0 else NEG
        PM1[r] = f1 if f1 > p1 else p1
        p1l = PM1L[r - 1] if r > 0 else NEG
        PM1L[r] = f1l if f1l > p1l else p1l

    return ans
```

## ALG_08　三态异斥与度数反演树规划（算法推理 · 极难（Extreme））

```python
def max_tree_beacon_value(
    n: int,
    edges: list[tuple[int, int]],
    vals: list[int],
    bonus: int,
) -> int:
    if n <= 0:
        return 0

    deg = [0] * n
    adj = [[] for _ in range(n)]
    for u, v in edges:
        adj[u].append(v)
        adj[v].append(u)
        deg[u] += 1
        deg[v] += 1

    parent = [-1] * n
    parent[0] = -2
    order = [0]
    idx = 0
    while idx < len(order):
        u = order[idx]
        idx += 1
        for v in adj[u]:
            if parent[v] == -1:
                parent[v] = u
                order.append(v)

    NEG = float("-inf")
    # 状态：0 休眠且尚无红子；1 休眠且已有 1 个红子；2 红塔；
    #       3 蓝塔且尚无休眠子；4 蓝塔且已有休眠子
    dp = [None] * n

    for u in reversed(order):
        g0 = 0
        g1 = NEG
        g2 = vals[u] if deg[u] % 2 == 0 else -vals[u]
        g3 = 2 * vals[u]
        g4 = NEG

        for v in adj[u]:
            if parent[v] != u:
                continue
            d = dp[v]
            vD0, vD1, vR, vB3, vB4 = d[0], d[1], d[2], d[3], d[4]

            ng0 = NEG
            ng1 = NEG
            ng2 = NEG
            ng3 = NEG
            ng4 = NEG

            # 休眠（无红子）可接：休眠子 / 蓝子
            b = vD0
            if vD1 > b:
                b = vD1
            if vB3 > b:
                b = vB3
            if vB4 > b:
                b = vB4
            if g0 > NEG and b > NEG:
                ng0 = g0 + b

            # 休眠（已有 1 红子）只能再接休眠子 / 蓝子
            if g1 > NEG and b > NEG:
                ng1 = g1 + b
            if g0 > NEG and vR > NEG:
                c = g0 + vR
                if c > ng1:
                    ng1 = c

            # 红塔只能接休眠子（无红子）或红子
            b = NEG
            if vD0 > NEG:
                b = vD0
            if vR > NEG:
                c = vR + bonus
                if c > b:
                    b = c
            if g2 > NEG and b > NEG:
                ng2 = g2 + b

            # 蓝塔（尚无休眠子）只能接蓝子（该蓝子必须自带休眠邻居）
            if g3 > NEG and vB4 > NEG:
                ng3 = g3 + vB4 - bonus

            # 蓝塔（已有休眠子）
            b = NEG
            if vD0 > NEG:
                b = vD0
            if vD1 > NEG and vD1 > b:
                b = vD1
            if vB4 > NEG:
                c = vB4 - bonus
                if c > b:
                    b = c
            if g4 > NEG and b > NEG:
                ng4 = g4 + b

            # 蓝塔由“尚无休眠子”转为“已有休眠子”
            if g3 > NEG:
                b2 = NEG
                if vD0 > NEG:
                    b2 = vD0
                if vD1 > NEG and vD1 > b2:
                    b2 = vD1
                if b2 > NEG:
                    c = g3 + b2
                    if c > ng4:
                        ng4 = c

            g0, g1, g2, g3, g4 = ng0, ng1, ng2, ng3, ng4

        dp[u] = (g0, g1, g2, g3, g4)

    r = dp[0]
    best = r[0]
    if r[1] > best:
        best = r[1]
    if r[2] > best:
        best = r[2]
    if r[4] > best:
        best = r[4]
    return best
```

## ALG_09　偶极惩罚与字典序开关网络（算法推理 · 极难（Extreme））

```python
def solve_switch_network(
    n: int,
    costs: list[tuple[int, int]],
    constraints: list[tuple],
    comp_penalty: int,
    require_odd_total: bool,
) -> tuple[int, list[int]] | None:
    if n == 0:
        return None if require_odd_total else (0, [])

    adj = [[] for _ in range(n)]
    fixes = []
    for c in constraints:
        kind = c[0]
        if kind == "EQ":
            u, v = c[1], c[2]
            adj[u].append((v, 0))
            adj[v].append((u, 0))
        elif kind == "NEQ":
            u, v = c[1], c[2]
            adj[u].append((v, 1))
            adj[v].append((u, 1))
        elif kind == "PARITY_LOCK":
            u, v = c[1], c[2]
            x = (u ^ v) & 1
            adj[u].append((v, x))
            adj[v].append((u, x))
        elif kind == "FIX":
            fixes.append((c[1], c[2]))

    comp_of = [-1] * n
    rel = [0] * n
    comps = []
    for root in range(n):
        if comp_of[root] != -1:
            continue
        cid = len(comps)
        comp_of[root] = cid
        rel[root] = 0
        st = [root]
        nodes = []
        while st:
            u = st.pop()
            nodes.append(u)
            for v, x in adj[u]:
                want = rel[u] ^ x
                if comp_of[v] == -1:
                    comp_of[v] = cid
                    rel[v] = want
                    st.append(v)
                elif rel[v] != want:
                    return None
        comps.append(nodes)

    K = len(comps)
    forced = [None] * K
    for u, val in fixes:
        c = comp_of[u]
        b = val ^ rel[u]
        if forced[c] is None:
            forced[c] = b
        elif forced[c] != b:
            return None

    opt = []
    for ci, nodes in enumerate(comps):
        size = len(nodes)
        c1 = 0
        for u in nodes:
            if rel[u] == 1:
                c1 += 1
        c0 = size - c1
        opts = []
        for b in (0, 1):
            if forced[ci] is not None and forced[ci] != b:
                continue
            cost = 0
            for u in nodes:
                cost += costs[u][b ^ rel[u]]
            cnt1 = c1 if b == 0 else c0
            if size >= 2 and (cnt1 & 1):
                cost += comp_penalty
            opts.append((b, cost, cnt1 & 1))
        if not opts:
            return None
        opt.append(opts)

    INF = float("inf")
    suffix = [[INF, INF] for _ in range(K + 1)]
    suffix[K][0] = 0
    for i in range(K - 1, -1, -1):
        for p in (0, 1):
            best = INF
            for (_b, cost, par) in opt[i]:
                v = cost + suffix[i + 1][p ^ par]
                if v < best:
                    best = v
            suffix[i][p] = best

    target = 1 if require_odd_total else 0
    total = suffix[0][target]
    if total == INF:
        return None

    assign = [0] * n
    need = target
    for i in range(K):
        nodes = comps[i]
        m = min(nodes)
        rem = suffix[i][need]
        pick = None
        bestx = 2
        for (b, cost, par) in opt[i]:
            if cost + suffix[i + 1][need ^ par] == rem:
                xv = b ^ rel[m]
                if xv < bestx:
                    bestx = xv
                    pick = (b, par)
        b, par = pick
        for u in nodes:
            assign[u] = b ^ rel[u]
        need ^= par

    return (total, assign)
```

## ALG_10　极值定位与奇偶加权子段和（算法推理 · 极难（Extreme））

```python
def sum_weird_subarray_scores(nums: list[int]) -> int:
    MOD = 1_000_000_007
    n = len(nums)
    if n < 2:
        return 0

    prevGE = [-1] * n
    nextGreater = [n] * n
    prevLT = [-1] * n
    nextLE = [n] * n

    st = []
    for i in range(n):
        v = nums[i]
        while st and nums[st[-1]] < v:
            st.pop()
        prevGE[i] = st[-1] if st else -1
        st.append(i)

    st = []
    for i in range(n - 1, -1, -1):
        v = nums[i]
        while st and nums[st[-1]] <= v:
            st.pop()
        nextGreater[i] = st[-1] if st else n
        st.append(i)

    st = []
    for i in range(n):
        v = nums[i]
        while st and nums[st[-1]] >= v:
            st.pop()
        prevLT[i] = st[-1] if st else -1
        st.append(i)

    st = []
    for i in range(n - 1, -1, -1):
        v = nums[i]
        while st and nums[st[-1]] > v:
            st.pop()
        nextLE[i] = st[-1] if st else n
        st.append(i)

    PC = [0] * (n + 1)    # coeff 前缀和
    PA = [0] * (n + 1)    # (-1)^r 前缀和
    PW = [0] * (n + 1)    # coeff*(-1)^r 前缀和
    PWR = [0] * (n + 1)   # coeff*(-1)^r*r 前缀和
    for r in range(n):
        c = 2 if (r & 1) else -1
        sg = -1 if (r & 1) else 1
        PC[r + 1] = PC[r] + c
        PA[r + 1] = PA[r] + sg
        PW[r + 1] = PW[r] + c * sg
        PWR[r + 1] = PWR[r] + c * sg * r

    total = 0
    for i in range(n):
        v = nums[i]
        ci = 2 if (i & 1) else -1

        # ---- 最大值最左位置 p = i ----
        cntL = i - prevGE[i]
        hi = nextGreater[i] - 1
        sumL = cntL * (cntL + 1) // 2
        Sr = PC[hi + 1] - PC[i]
        total += v * (sumL * Sr - ci)

        # ---- 最小值最右位置 q = i ----
        lo = prevLT[i] + 1
        hi2 = nextLE[i] - 1
        sumLalt = PA[i + 1] - PA[lo]
        sumRterm = (PWR[hi2 + 1] - PWR[i]) - (i - 1) * (PW[hi2 + 1] - PW[i])
        total += v * (sumLalt * sumRterm - ci)

    return total % MOD
```

## BUG_01　多币种分账账本静默舍入（缺陷修复 · 困难（Hard））

```python
from decimal import Decimal, ROUND_HALF_UP, InvalidOperation


_MISSING = object()


def _to_decimal(value) -> Decimal:
    if isinstance(value, Decimal):
        return value
    if isinstance(value, bool):
        return Decimal(int(value))
    if isinstance(value, int):
        return Decimal(value)
    return Decimal(str(value))


def _round_half_up(value: Decimal) -> int:
    return int(value.quantize(Decimal(1), rounding=ROUND_HALF_UP))


class _LegacyBatchContext:
    def __init__(self, config: dict):
        self.rates = dict(config.get("rates") or {})
        raw_tiers = config.get("fee_tiers") or [(0, 0)]
        self.fee_tiers = sorted(
            ((int(item[0]), int(item[1])) for item in raw_tiers),
            key=lambda x: x[0],
        )
        self.platform_account = config.get("platform_account", "_platform")
        self.accounts: dict[str, int] = {}
        self.charges: dict[str, dict] = {}
        self.orders: dict[str, dict] = {}
        self.seen_events: set[str] = set()
        self.total_gross = 0
        self.total_refunded = 0
        self.platform_fee = 0

    # ---------- 基础工具 ----------

    def _credit(self, account: str, delta: int) -> None:
        self.accounts[account] = self.accounts.get(account, 0) + int(delta)

    def _pick_tier_bps(self, gross_cents: int) -> int:
        if not self.fee_tiers:
            return 0
        chosen = self.fee_tiers[0][1]
        best_threshold = None
        for threshold, bps in self.fee_tiers:
            if gross_cents >= threshold:
                if best_threshold is None or threshold >= best_threshold:
                    best_threshold = threshold
                    chosen = bps
        return chosen

    def _convert_to_cents(self, currency: str, amount) -> int:
        rate_raw = self.rates.get(currency, "1.0")
        try:
            rate = _to_decimal(rate_raw)
        except (InvalidOperation, ValueError, TypeError):
            rate = Decimal(1)
        try:
            val = _to_decimal(amount)
        except (InvalidOperation, ValueError, TypeError):
            return 0
        return _round_half_up(val * rate * Decimal(100))

    @staticmethod
    def _hamilton(net_cents: int, splits: list) -> list:
        """最大余数法（Hamilton）：返回 [(account, cents)]，总和严格等于 net_cents。"""
        n = len(splits)
        bases = []
        rems = []
        for _acc, bps in splits:
            prod = int(net_cents) * int(bps)
            bases.append(prod // 10000)
            rems.append(prod % 10000)
        leftover = int(net_cents) - sum(bases)
        order = sorted(range(n), key=lambda i: (-rems[i], i))
        if leftover > 0 and n > 0:
            for k in range(leftover):
                bases[order[k % n]] += 1
        elif leftover < 0 and n > 0:
            for k in range(-leftover):
                bases[order[n - 1 - (k % n)]] -= 1
        return [(splits[i][0], bases[i]) for i in range(n)]

    @staticmethod
    def _merge_parts(parts: list) -> dict:
        merged: dict[str, int] = {}
        for acc, val in parts:
            merged[acc] = merged.get(acc, 0) + int(val)
        return merged

    def _ensure_order(self, order_id: str) -> dict:
        if order_id not in self.orders:
            self.orders[order_id] = {
                "gross": 0,
                "refunded": 0,
                "fee_charged": 0,
                "fee_refunded": 0,
            }
        return self.orders[order_id]

    # ---------- 事件处理 ----------

    def _handle_charge(self, ev: dict) -> None:
        eid = ev["event_id"]
        oid = ev["order_id"]
        splits = ev.get("splits") or []
        if not splits:
            return
        gross = self._convert_to_cents(ev["currency"], ev["amount"])
        if gross <= 0:
            return
        bps = self._pick_tier_bps(gross)
        fee = (gross * bps + 5000) // 10000
        if fee > gross:
            fee = gross
        net = gross - fee
        parts = self._hamilton(net, splits)
        allocs = self._merge_parts(parts)
        for acc, part in allocs.items():
            self._credit(acc, part)
        self._credit(self.platform_account, fee)
        self.platform_fee += fee
        self.total_gross += gross
        st = self._ensure_order(oid)
        st["gross"] += gross
        st["fee_charged"] += fee
        self.charges[eid] = {
            "order_id": oid,
            "currency": ev["currency"],
            "gross": gross,
            "remaining_gross": gross,
            "fee": fee,
            "remaining_fee": fee,
            "net": net,
            "splits": list(splits),
            "allocated": dict(allocs),
            "remaining_alloc": dict(allocs),
        }

    def _handle_refund(self, ev: dict) -> None:
        parent_id = ev.get("parent_id", "")
        charge = self.charges.get(parent_id)
        if charge is None:
            return
        req_gross = self._convert_to_cents(ev["currency"], ev["amount"])
        if req_gross <= 0 or charge["remaining_gross"] <= 0:
            return
        eff_gross = min(req_gross, charge["remaining_gross"])
        is_final = eff_gross >= charge["remaining_gross"]

        if is_final:
            # 全额退尽：佣金退回原单剩余未退佣金，各方按剩余已分账金额原路冲销，
            # 保证订单净扣佣金与各方净得严格归零。
            ref_fee = charge["remaining_fee"]
            reversal = dict(charge["remaining_alloc"])
        else:
            # 部分退款：不得重走阶梯，按原单实际费率比例四舍五入。
            den = charge["gross"]
            num = charge["fee"] * eff_gross
            ref_fee = (2 * num + den) // (2 * den) if den > 0 else 0
            if ref_fee > charge["remaining_fee"]:
                ref_fee = charge["remaining_fee"]
            if ref_fee < 0:
                ref_fee = 0
            ref_net = eff_gross - ref_fee
            reversal = self._merge_parts(self._hamilton(ref_net, charge["splits"]))

        for acc, part in reversal.items():
            self._credit(acc, -part)
            charge["remaining_alloc"][acc] = (
                charge["remaining_alloc"].get(acc, 0) - part
            )
        self._credit(self.platform_account, -ref_fee)
        charge["remaining_gross"] -= eff_gross
        charge["remaining_fee"] -= ref_fee
        self.platform_fee -= ref_fee
        self.total_refunded += eff_gross
        st = self._ensure_order(charge["order_id"])
        st["refunded"] += eff_gross
        st["fee_refunded"] += ref_fee

    def _handle_adjust(self, ev: dict) -> None:
        acc = ev.get("account")
        if not acc:
            return
        delta = self._convert_to_cents(ev.get("currency", "CNY"), ev["amount"])
        if delta == 0:
            return
        self._credit(acc, delta)

    # ---------- 校验 ----------

    def _validate_event_shape(self, ev: dict) -> bool:
        if not isinstance(ev, dict):
            return False
        eid = ev.get("event_id")
        etype = ev.get("type")
        if not eid or etype not in ("CHARGE", "REFUND", "ADJUST"):
            return False
        if etype in ("CHARGE", "REFUND") and not ev.get("order_id"):
            return False
        if "amount" not in ev:
            return False
        return True

    def _validate_splits(self, splits: list) -> bool:
        if not splits:
            return False
        total_bps = 0
        for item in splits:
            if len(item) != 2 or not item[0]:
                return False
            total_bps += int(item[1])
        return total_bps == 10000

    def _record_audit_entry(self, eid, etype, order_id, gross, fee) -> None:
        if not hasattr(self, "_audit_log"):
            self._audit_log = []
        self._audit_log.append((eid, etype, order_id, gross, fee))

    def process(self, events: list) -> None:
        for ev in events:
            if not self._validate_event_shape(ev):
                continue
            eid = ev["event_id"]
            if eid in self.seen_events:
                continue
            self.seen_events.add(eid)
            etype = ev.get("type")
            if etype == "CHARGE":
                if self._validate_splits(ev.get("splits") or []):
                    self._handle_charge(ev)
                    self._record_audit_entry(
                        eid, etype, ev["order_id"], self.total_gross, self.platform_fee
                    )
            elif etype == "REFUND":
                self._handle_refund(ev)
                self._record_audit_entry(
                    eid, etype, ev.get("order_id", ""), self.total_refunded, self.platform_fee
                )
            elif etype == "ADJUST":
                self._handle_adjust(ev)
                self._record_audit_entry(
                    eid, etype, ev.get("order_id", ""), 0, self.platform_fee
                )

    def build_report(self) -> dict:
        clean_accounts = {
            k: int(v)
            for k, v in self.accounts.items()
            if k != self.platform_account
        }
        clean_orders = {}
        for oid, st in self.orders.items():
            clean_orders[oid] = {
                "gross": int(st["gross"]),
                "refunded": int(st["refunded"]),
                "fee_charged": int(st["fee_charged"]),
                "fee_refunded": int(st["fee_refunded"]),
            }
        return {
            "accounts": clean_accounts,
            "platform_fee": int(self.platform_fee),
            "total_gross": int(self.total_gross),
            "total_refunded": int(self.total_refunded),
            "order_states": clean_orders,
        }


def settle_billing_ledger(events: list, config: dict) -> dict:
    ctx = _LegacyBatchContext(config)
    ctx.process(events)
    return ctx.build_report()
```

## BUG_02　批次库存先到期先出静默污染（缺陷修复 · 困难（Hard））

```python
import copy


class _InventoryEngine:
    def __init__(self, initial_batches: list):
        self.batches: dict = {}
        self.sku_index: dict = {}
        self.reservations: dict = {}
        self.shortages: list = []
        self.total_shipped = 0
        for b in initial_batches or []:
            key = (b["warehouse"], b["batch_id"])
            # 缺陷 1 修复：整条记录深拷贝，嵌套 attrs（多层可变结构）必须与调用方输入完全隔离
            copied = copy.deepcopy(dict(b))
            copied.setdefault("reserved", 0)
            copied.setdefault("attrs", {})
            copied["qty"] = int(copied.get("qty", 0))
            copied["reserved"] = int(copied.get("reserved", 0))
            copied["attrs"] = copy.deepcopy(copied.get("attrs") or {})
            self.batches[key] = copied
            self.sku_index.setdefault(
                (copied["warehouse"], copied["sku"]), set()
            ).add(key)

    def _index_add(self, key: tuple, warehouse: str, sku: str) -> None:
        self.sku_index.setdefault((warehouse, sku), set()).add(key)

    @staticmethod
    def _available(rec: dict) -> int:
        return rec["qty"] - rec["reserved"]

    def _collect_candidates(self, warehouse: str, sku: str) -> list:
        # 性能修复：按 (warehouse, sku) 走索引，避免每次操作全量扫描所有批次
        matched = []
        for key in self.sku_index.get((warehouse, sku), ()):
            rec = self.batches.get(key)
            if rec is None:
                continue
            if rec["warehouse"] != warehouse or rec["sku"] != sku:
                continue
            attrs = rec.get("attrs") or {}
            if not attrs.get("quarantine", False):
                matched.append((key, rec))
        matched.sort(key=lambda item: (item[1]["expiry"], item[0][1]))
        return matched

    def _handle_inbound(self, op: dict) -> None:
        wh = op["warehouse"]
        bid = op["batch_id"]
        key = (wh, bid)
        qty = int(op.get("qty", 0))
        if qty <= 0:
            return
        if key in self.batches:
            # 合并：仅叠加物理量，既有 reserved 与 attrs 原样保留
            self.batches[key]["qty"] += qty
            return
        self.batches[key] = {
            "batch_id": bid,
            "warehouse": wh,
            "sku": op["sku"],
            "expiry": op["expiry"],
            "qty": qty,
            "reserved": 0,
            "attrs": copy.deepcopy(op.get("attrs") or {}),
        }
        self._index_add(key, wh, op["sku"])

    def _handle_reserve(self, op: dict) -> None:
        req_id = op["req_id"]
        wh = op["warehouse"]
        sku = op["sku"]
        need = int(op.get("qty", 0))
        if need <= 0 or req_id in self.reservations:
            return
        candidates = self._collect_candidates(wh, sku)
        rem = need
        allocs: dict = {}
        for (_, bid), rec in candidates:
            if rem == 0:
                break
            avail = self._available(rec)
            # 缺陷 2 修复：零可用量的幽灵批次必须跳过（continue），绝不可 break 提前中断
            if avail <= 0:
                continue
            take = avail if avail < rem else rem
            rec["reserved"] += take
            allocs[bid] = allocs.get(bid, 0) + take
            rem -= take
        allocated = need - rem
        status = "RESERVED" if rem == 0 else ("PARTIAL" if allocated > 0 else "FAILED")
        self.reservations[req_id] = {
            "warehouse": wh,
            "sku": sku,
            "status": status,
            "requested": need,
            "allocated": allocated,
            "allocations": allocs,
        }
        if rem > 0:
            self.shortages.append({
                "req_id": req_id,
                "warehouse": wh,
                "sku": sku,
                "shortage": rem,
            })

    def _handle_release(self, op: dict) -> None:
        req_id = op["req_id"]
        res = self.reservations.get(req_id)
        if res is None or res["status"] in ("SHIPPED", "RELEASED"):
            return
        wh = res["warehouse"]
        for bid, cnt in res["allocations"].items():
            rec = self.batches.get((wh, bid))
            if rec is not None:
                rec["reserved"] = max(0, rec["reserved"] - cnt)
        res["status"] = "RELEASED"

    def _handle_ship(self, op: dict) -> None:
        req_id = op.get("req_id")
        if req_id and req_id in self.reservations:
            res = self.reservations[req_id]
            if res["status"] in ("SHIPPED", "RELEASED"):
                return
            wh = res["warehouse"]
            shipped_here = 0
            for bid, cnt in res["allocations"].items():
                rec = self.batches.get((wh, bid))
                if rec is not None:
                    actual = min(cnt, rec["qty"])
                    rec["qty"] -= actual
                    rec["reserved"] = max(0, rec["reserved"] - actual)
                    shipped_here += actual
            res["status"] = "SHIPPED"
            self.total_shipped += shipped_here
            return
        if op.get("immediate", False):
            wh = op["warehouse"]
            sku = op["sku"]
            need = int(op.get("qty", 0))
            if need <= 0:
                return
            rem = need
            for (_, _bid), rec in self._collect_candidates(wh, sku):
                if rem == 0:
                    break
                avail = self._available(rec)
                if avail <= 0:
                    continue
                take = avail if avail < rem else rem
                rec["qty"] -= take
                rem -= take
                self.total_shipped += take

    def _handle_transfer(self, op: dict) -> None:
        from_wh = op["from_warehouse"]
        to_wh = op["to_warehouse"]
        src_bid = op["batch_id"]
        dst_bid = op.get("new_batch_id", src_bid)
        tqty = int(op.get("qty", 0))
        src_key = (from_wh, src_bid)
        src = self.batches.get(src_key)
        if src is None or tqty <= 0:
            return
        avail = self._available(src)
        if avail <= 0:
            return
        move_qty = min(avail, tqty)
        src["qty"] -= move_qty
        dst_key = (to_wh, dst_bid)
        if dst_key in self.batches:
            dst = self.batches[dst_key]
            dst["qty"] += move_qty
        else:
            # 缺陷 1 修复：拆分新批次时对 attrs 深拷贝，后续 attr_updates / add_tags
            # 只能作用于目标仓副本，绝不能污染原仓剩余批次与原始输入。
            dst = {
                "batch_id": dst_bid,
                "warehouse": to_wh,
                "sku": src["sku"],
                "expiry": src["expiry"],
                "qty": move_qty,
                "reserved": 0,
                "attrs": copy.deepcopy(src.get("attrs") or {}),
            }
            self.batches[dst_key] = dst
            self._index_add(dst_key, to_wh, dst["sku"])
        updates = op.get("attr_updates")
        if updates:
            dst["attrs"].update(copy.deepcopy(dict(updates)))
        add_tags = op.get("add_tags")
        if add_tags:
            tags = dst["attrs"].setdefault("tags", [])
            if not isinstance(tags, list):
                tags = list(tags)
                dst["attrs"]["tags"] = tags
            tags.extend(list(add_tags))

    def run(self, operations: list) -> dict:
        for op in operations or []:
            if not isinstance(op, dict):
                continue
            kind = op.get("op")
            if kind == "INBOUND":
                self._handle_inbound(op)
            elif kind == "RESERVE":
                self._handle_reserve(op)
            elif kind == "RELEASE":
                self._handle_release(op)
            elif kind == "SHIP":
                self._handle_ship(op)
            elif kind == "TRANSFER":
                self._handle_transfer(op)
        clean_batches = {}
        for key, rec in self.batches.items():
            clean_batches[key] = {
                "warehouse": rec["warehouse"],
                "sku": rec["sku"],
                "expiry": rec["expiry"],
                "qty": rec["qty"],
                "reserved": rec["reserved"],
                "attrs": copy.deepcopy(rec.get("attrs") or {}),
            }
        clean_res = {}
        for rid, res in self.reservations.items():
            clean_res[rid] = {
                "status": res["status"],
                "requested": res["requested"],
                "allocated": res["allocated"],
                "allocations": dict(res["allocations"]),
            }
        return {
            "batches": clean_batches,
            "reservations": clean_res,
            "shortages": list(self.shortages),
            "total_shipped": self.total_shipped,
        }


def reconcile_inventory_batches(
    initial_batches: list,
    operations: list,
) -> dict:
    engine = _InventoryEngine(initial_batches)
    return engine.run(operations)
```

## BUG_03　灰度规则引擎状态泄露与假值（缺陷修复 · 困难（Hard））

```python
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
```

## BUG_04　传感器时序清洗与分桶偏移（缺陷修复 · 困难（Hard））

```python
class _TimeseriesCleaner:
    def __init__(self, origin_ms: int, bucket_ms: int, outlier_delta: float, max_gap_buckets: int):
        if bucket_ms <= 0:
            raise ValueError("bucket_ms must be positive")
        self.origin_ms = origin_ms
        self.bucket_ms = bucket_ms
        self.outlier_delta = outlier_delta
        self.max_gap_buckets = max(0, max_gap_buckets)

    def _normalize_inputs(self, readings: list) -> list:
        sanitized: list = []
        for item in readings or []:
            try:
                if len(item) != 2:
                    continue
            except TypeError:
                continue
            try:
                ts = int(item[0])
                val = float(item[1])
            except (TypeError, ValueError):
                continue
            if val != val:
                continue
            if val in (float("inf"), float("-inf")):
                continue
            sanitized.append((ts, val))
        return sanitized

    def _dedup_sorted(self, readings: list) -> list:
        ordered = sorted(readings, key=lambda x: x[0])
        merged: list = []
        cur_ts = ordered[0][0]
        acc = 0.0
        cnt = 0
        for ts, val in ordered:
            if ts == cur_ts:
                acc += float(val)
                cnt += 1
            else:
                merged.append((cur_ts, acc / cnt))
                cur_ts = ts
                acc = float(val)
                cnt = 1
        merged.append((cur_ts, acc / cnt))
        return merged

    def _filter_outliers(self, points: list) -> list:
        """缺陷 1 修复：不原地 del + 自增下标，改为构建新序列。

        原实现删除元素后继续 idx += 1，导致紧跟其后的第二个离群点被跳过漏删。
        这里按时间从左到右单向阶跃过滤，last_valid 只在保留点更新。
        """
        if len(points) <= 1:
            return list(points)
        kept: list = [points[0]]
        last_valid = points[0][1]
        for ts, val in points[1:]:
            if abs(val - last_valid) > self.outlier_delta:
                continue
            kept.append((ts, val))
            last_valid = val
        return kept

    def _bucketize(self, points: list) -> dict:
        groups: dict = {}
        for ts, val in points:
            # 缺陷 2a 修复：必须使用数学向下取整的整数除法，
            # 负时间戳（ts < origin_ms）也要向负无穷取整，禁止 int() 向零截断。
            b_idx = (ts - self.origin_ms) // self.bucket_ms
            if b_idx not in groups:
                groups[b_idx] = [val, 1]
            else:
                groups[b_idx][0] += val
                groups[b_idx][1] += 1
        buckets: dict = {}
        for b_idx, (total_v, cnt) in groups.items():
            buckets[b_idx] = (total_v / cnt, cnt)
        return buckets

    def _build_gap_entries(self, left_idx: int, left_val: float, right_idx: int, right_val: float) -> list:
        gap = right_idx - left_idx - 1
        entries: list = []
        if gap <= 0:
            return entries
        # 缺陷 2b 修复：是否允许插值由整段 gap 长度决定（gap <= max_gap_buckets），
        # 而非按空桶序号 k 逐个判断，否则长断档的前若干个桶会被错误造值。
        allow_interp = gap <= self.max_gap_buckets
        step = (right_val - left_val) / (gap + 1)
        for k in range(1, gap + 1):
            b_idx = left_idx + k
            start_ts = self.origin_ms + b_idx * self.bucket_ms
            if allow_interp:
                val = round(left_val + step * k, 4)
                entries.append({
                    "bucket_idx": b_idx,
                    "bucket_start": start_ts,
                    "value": val,
                    "count": 0,
                    "interpolated": True,
                })
            else:
                entries.append({
                    "bucket_idx": b_idx,
                    "bucket_start": start_ts,
                    "value": None,
                    "count": 0,
                    "interpolated": False,
                })
        return entries

    def _compute_quality_stats(self, timeline: list) -> dict:
        raw_count = 0
        interp_count = 0
        missing_count = 0
        min_val = None
        max_val = None
        for row in timeline:
            v = row["value"]
            if v is None:
                missing_count += 1
            else:
                if min_val is None or v < min_val:
                    min_val = v
                if max_val is None or v > max_val:
                    max_val = v
                if row["interpolated"]:
                    interp_count += 1
                else:
                    raw_count += 1
        return {
            "raw_buckets": raw_count,
            "interpolated_buckets": interp_count,
            "missing_buckets": missing_count,
            "min_val": min_val,
            "max_val": max_val,
        }

    def _assemble_timeline(self, buckets: dict) -> list:
        keys = sorted(buckets.keys())
        timeline: list = []
        prev_idx = None
        prev_val = None
        for b_idx in keys:
            mean_val, cnt = buckets[b_idx]
            if prev_idx is not None and b_idx - prev_idx > 1:
                timeline.extend(self._build_gap_entries(prev_idx, prev_val, b_idx, mean_val))
            timeline.append({
                "bucket_idx": b_idx,
                "bucket_start": self.origin_ms + b_idx * self.bucket_ms,
                "value": round(mean_val, 4),
                "count": cnt,
                "interpolated": False,
            })
            prev_idx = b_idx
            prev_val = mean_val
        self._last_stats = self._compute_quality_stats(timeline)
        return timeline

    def run(self, readings: list) -> list:
        sanitized = self._normalize_inputs(readings)
        if not sanitized:
            self._last_stats = self._compute_quality_stats([])
            return []
        deduped = self._dedup_sorted(sanitized)
        cleaned = self._filter_outliers(deduped)
        if not cleaned:
            self._last_stats = self._compute_quality_stats([])
            return []
        buckets = self._bucketize(cleaned)
        return self._assemble_timeline(buckets)


def merge_sensor_timeseries(
    readings: list,
    origin_ms: int,
    bucket_ms: int,
    outlier_delta: float,
    max_gap_buckets: int,
) -> list:
    cleaner = _TimeseriesCleaner(origin_ms, bucket_ms, outlier_delta, max_gap_buckets)
    return cleaner.run(readings)
```

## BUG_05　限价撮合与冰山单静默错序（缺陷修复 · 极难（Extreme））

```python
from collections import deque
import heapq


class _OrderBookEngine:
    def __init__(self):
        self.buy_prices: list = []
        self.sell_prices: list = []
        self.buy_levels: dict = {}
        self.sell_levels: dict = {}
        self.buy_qty: dict = {}
        self.sell_qty: dict = {}
        self.orders: dict = {}
        self.trades: list = []
        self.cancelled: list = []

    # ---------- 档位辅助 ----------

    def _level_map(self, side: str) -> tuple:
        if side == "BUY":
            return self.buy_levels, self.buy_qty, self.buy_prices
        return self.sell_levels, self.sell_qty, self.sell_prices

    def _push_price(self, side: str, price: int) -> None:
        if side == "BUY":
            heapq.heappush(self.buy_prices, -price)
        else:
            heapq.heappush(self.sell_prices, price)

    def _best_opp_price(self, incoming_side: str):
        if incoming_side == "BUY":
            while self.sell_prices:
                p = self.sell_prices[0]
                q = self.sell_levels.get(p)
                if q and self.sell_qty.get(p, 0) > 0:
                    return p
                heapq.heappop(self.sell_prices)
            return None
        while self.buy_prices:
            p = -self.buy_prices[0]
            q = self.buy_levels.get(p)
            if q and self.buy_qty.get(p, 0) > 0:
                return p
            heapq.heappop(self.buy_prices)
        return None

    @staticmethod
    def _price_crosses(incoming_side: str, my_price: int, opp_price: int) -> bool:
        if incoming_side == "BUY":
            return my_price >= opp_price
        return my_price <= opp_price

    def _drop_level_if_empty(self, side: str, price: int) -> None:
        levels, qty_map, _ = self._level_map(side)
        q = levels.get(price)
        if q is not None:
            while q and not q[0]["active"]:
                q.popleft()
            if not q:
                levels.pop(price, None)
                qty_map.pop(price, None)

    # ---------- 挂单 / 撤单 ----------

    def _cancel_resting(self, order: dict, deduct_depth: bool = True) -> None:
        if not order["active"]:
            return
        order["active"] = False
        side = order["side"]
        price = order["price"]
        levels, qty_map, _ = self._level_map(side)
        if deduct_depth:
            # 缺陷 2 修复：撤单必须同步扣减该价格档位的公开汇总深度 level_qty，
            # 否则自成交保护（STP）撤单后档位深度会被虚增。
            qty_map[price] = max(0, qty_map.get(price, 0) - order["visible"])
        order["visible"] = 0
        order["hidden"] = 0
        self.cancelled.append(order["order_id"])
        self._drop_level_if_empty(side, price)

    def _add_resting(self, order_id: str, trader: str, side: str, price: int, rem_qty: int, peak) -> None:
        if rem_qty <= 0:
            return
        if peak is None or peak <= 0:
            visible = rem_qty
            hidden = 0
            eff_peak = 0
        else:
            visible = min(rem_qty, peak)
            hidden = rem_qty - visible
            eff_peak = peak
        order = {
            "order_id": order_id,
            "trader": trader,
            "side": side,
            "price": price,
            "visible": visible,
            "hidden": hidden,
            "peak": eff_peak,
            "active": True,
        }
        self.orders[order_id] = order
        levels, qty_map, _ = self._level_map(side)
        if price not in levels:
            levels[price] = deque()
            qty_map[price] = 0
            self._push_price(side, price)
        levels[price].append(order)
        qty_map[price] += visible

    # ---------- 撮合 ----------

    def _record_trade(self, incoming_id: str, incoming_side: str, resting: dict, trade_qty: int) -> None:
        if incoming_side == "BUY":
            buy_id, sell_id = incoming_id, resting["order_id"]
        else:
            buy_id, sell_id = resting["order_id"], incoming_id
        self.trades.append({
            "buy_id": buy_id,
            "sell_id": sell_id,
            "price": resting["price"],
            "qty": trade_qty,
        })

    def _match_incoming(self, order_id: str, trader: str, side: str, price: int, qty: int, peak) -> None:
        opp_side = "SELL" if side == "BUY" else "BUY"
        opp_levels, opp_qty_map, _ = self._level_map(opp_side)
        rem = qty
        while rem > 0:
            best_p = self._best_opp_price(side)
            if best_p is None or not self._price_crosses(side, price, best_p):
                break
            q = opp_levels.get(best_p)
            if not q:
                opp_levels.pop(best_p, None)
                opp_qty_map.pop(best_p, None)
                continue
            while q and rem > 0:
                head = q[0]
                if not head["active"]:
                    q.popleft()
                    continue
                if head["trader"] == trader:
                    # 自成交保护：整单（含 hidden）作废，并从档位深度中准确扣除其剩余可见量
                    q.popleft()
                    self._cancel_resting(head, deduct_depth=True)
                    continue
                take = head["visible"] if head["visible"] < rem else rem
                head["visible"] -= take
                opp_qty_map[best_p] = max(0, opp_qty_map.get(best_p, 0) - take)
                rem -= take
                self._record_trade(order_id, side, head, take)
                if head["visible"] == 0:
                    if head["hidden"] > 0:
                        # 缺陷 1 修复：可见片被吃尽后必须出队，并按新展示片重新排到
                        # 同价格档位队列末尾（队尾 FIFO），不得继续霸占队头插队。
                        replenish = min(head["hidden"], head["peak"])
                        head["hidden"] -= replenish
                        head["visible"] = replenish
                        opp_qty_map[best_p] = opp_qty_map.get(best_p, 0) + replenish
                        q.popleft()
                        q.append(head)
                    else:
                        head["active"] = False
                        q.popleft()
            if not q:
                opp_levels.pop(best_p, None)
                opp_qty_map.pop(best_p, None)
        if rem > 0:
            self._add_resting(order_id, trader, side, price, rem, peak)

    def process(self, events: list) -> dict:
        for ev in events or []:
            if not isinstance(ev, dict):
                continue
            etype = ev.get("type")
            if etype == "CANCEL":
                oid = ev.get("order_id", "")
                ord_obj = self.orders.get(oid)
                if ord_obj and ord_obj["active"]:
                    self._cancel_resting(ord_obj, deduct_depth=True)
            elif etype in ("LIMIT", "ICEBERG"):
                oid = ev.get("order_id")
                if not oid or oid in self.orders:
                    continue
                try:
                    qty = int(ev.get("qty", 0))
                    price = int(ev["price"])
                except (KeyError, TypeError, ValueError):
                    continue
                if qty <= 0:
                    continue
                peak = None
                if etype == "ICEBERG":
                    try:
                        peak = int(ev["peak"])
                    except (KeyError, TypeError, ValueError):
                        peak = None
                side = ev.get("side")
                if side not in ("BUY", "SELL"):
                    continue
                self._match_incoming(oid, ev.get("trader", ""), side, price, qty, peak)

        buys = sorted(
            ((p, q) for p, q in self.buy_qty.items() if q > 0),
            key=lambda x: -x[0],
        )
        sells = sorted(
            ((p, q) for p, q in self.sell_qty.items() if q > 0),
            key=lambda x: x[0],
        )
        resting = {
            oid: {
                "side": o["side"],
                "price": o["price"],
                "visible": o["visible"],
                "hidden": o["hidden"],
            }
            for oid, o in self.orders.items()
            if o["active"]
        }
        return {
            "trades": self.trades,
            "book": {"BUY": buys, "SELL": sells},
            "cancelled": self.cancelled,
            "resting": resting,
        }


def route_order_matching(events: list) -> dict:
    return _OrderBookEngine().process(events)
```

## BUG_06　多角色权限策略与路径鉴权修复（缺陷修复 · 极难（Extreme））

```python
def _clean_path_token(raw_path):
    if not raw_path:
        return "/"
    parts = []
    for seg in str(raw_path).split("/"):
        if seg:
            parts.append(seg)
    if not parts:
        return "/"
    return "/" + "/".join(parts)


def _split_action_tokens(raw_actions):
    out = []
    if not isinstance(raw_actions, (list, tuple, set)):
        return out
    for item in raw_actions:
        s = str(item).strip().upper()
        if s and s not in out:
            out.append(s)
    return out


class _PolicyCompileContext:
    def __init__(self, role_defs, binding_rows):
        self.role_map = {}
        self.binding_index = {}
        self.inherit_cache = {}
        self._effective_cache = {}
        self.audit_hits = 0
        self._ingest_roles(role_defs)
        self._ingest_bindings(binding_rows)

    def _ingest_roles(self, role_defs):
        for r in role_defs or []:
            if not isinstance(r, dict):
                continue
            rname = str(r.get("name", "")).strip()
            if not rname:
                continue
            parents = []
            for p in r.get("parents", []) or []:
                pname = str(p).strip()
                if pname and pname not in parents:
                    parents.append(pname)
            norm_rules = []
            for rule in r.get("rules", []) or []:
                if not isinstance(rule, dict):
                    continue
                eff = str(rule.get("effect", "DENY")).strip().upper()
                if eff not in ("ALLOW", "DENY"):
                    eff = "DENY"
                rpath = _clean_path_token(rule.get("path", "/"))
                is_wildcard = False
                base_prefix = rpath
                if rpath == "/*":
                    is_wildcard = True
                    base_prefix = "/"
                elif rpath.endswith("/*"):
                    is_wildcard = True
                    base_prefix = rpath[:-2] or "/"
                prio_raw = rule.get("priority", 0)
                try:
                    prio = int(prio_raw)
                except (TypeError, ValueError):
                    prio = 0
                acts = _split_action_tokens(rule.get("actions", []))
                if not acts:
                    continue
                norm_rules.append({
                    "effect": eff,
                    "raw_path": rpath,
                    "prefix": base_prefix,
                    "wildcard": is_wildcard,
                    "priority": prio,
                    "actions": acts,
                    "role": rname,
                })
            self.role_map[rname] = {
                "name": rname,
                "parents": parents,
                "rules": norm_rules,
            }

    def _ingest_bindings(self, binding_rows):
        for b in binding_rows or []:
            if not isinstance(b, dict):
                continue
            principal = str(b.get("principal", "")).strip()
            tenant = str(b.get("tenant", "")).strip()
            role = str(b.get("role", "")).strip()
            if not principal or not tenant or not role:
                continue
            try:
                exp = int(b.get("expires_at", 0))
            except (TypeError, ValueError):
                exp = 0
            key = (principal, tenant)
            if key not in self.binding_index:
                self.binding_index[key] = []
            self.binding_index[key].append((role, exp))

    def expand_role_tree(self, root_role):
        if root_role in self.inherit_cache:
            return self.inherit_cache[root_role]
        visited = set()
        ordered = []
        stack = [root_role]
        while stack:
            cur = stack.pop()
            if cur in visited:
                continue
            visited.add(cur)
            if cur not in self.role_map:
                continue
            ordered.append(cur)
            for p in reversed(self.role_map[cur]["parents"]):
                if p not in visited:
                    stack.append(p)
        self.inherit_cache[root_role] = ordered
        return ordered

    def _build_effective_bundle(self, active_roots):
        """按生效绑定展开角色继承并汇总全部规则，同时建立动作倒排索引。

        缺陷修复：原实现用 (path, action, priority) 作槽位去重，导致同路径同动作同优先级的
        DENY 规则会被后遍历到的 ALLOW 覆盖（反之亦然），破坏“最高优先级内显式拒绝优先”。
        这里必须保留全部规则，逐条参与判决。
        性能修复：按生效绑定集合缓存汇总结果，并建立 action 倒排索引，避免每条查询重建全表。
        """
        seen_roles = []
        seen_set = set()
        for root in active_roots:
            for rname in self.expand_role_tree(root):
                if rname not in seen_set:
                    seen_set.add(rname)
                    seen_roles.append(rname)
        merged = []
        by_action = {}
        by_path = {}
        by_prefix = {}
        global_rules = []
        for rname in seen_roles:
            spec = self.role_map.get(rname)
            if not spec:
                continue
            for rule in spec["rules"]:
                merged.append(rule)
                for act in rule["actions"]:
                    by_action.setdefault(act, []).append(rule)
                if not rule["wildcard"]:
                    by_path.setdefault(rule["raw_path"], []).append(rule)
                elif rule["prefix"] == "/":
                    global_rules.append(rule)
                else:
                    by_prefix.setdefault(rule["prefix"], []).append(rule)
        return {
            "rules": merged,
            "by_action": by_action,
            "by_path": by_path,
            "by_prefix": by_prefix,
            "global": global_rules,
        }

    def collect_effective_rules(self, principal, tenant, now_ts):
        active_roots = []
        for role_name, exp in self.binding_index.get((principal, tenant), []):
            if now_ts < exp:
                active_roots.append(role_name)
        if not active_roots:
            return {"rules": [], "by_action": {}, "by_path": {},
                    "by_prefix": {}, "global": []}
        key = (principal, tenant, tuple(sorted(set(active_roots))))
        bundle = self._effective_cache.get(key)
        if bundle is None:
            bundle = self._build_effective_bundle(active_roots)
            self._effective_cache[key] = bundle
        return bundle

    @staticmethod
    def match_single_rule(rule, req_path, req_act):
        actions = rule["actions"]
        if "*" not in actions and req_act not in actions:
            return False
        if not rule["wildcard"]:
            return req_path == rule["raw_path"]
        prefix = rule["prefix"]
        if prefix == "/":
            return True
        # 缺陷修复：通配前缀必须严格在 "/" 边界匹配，
        # 禁止用 startswith(prefix) 让 /api/admin/* 误命中 /api/administrator。
        if req_path == prefix:
            return True
        return req_path.startswith(prefix + "/")

    def evaluate_query(self, query):
        principal = str(query.get("principal", "")).strip()
        tenant = str(query.get("tenant", "")).strip()
        req_path = _clean_path_token(query.get("path", "/"))
        req_act = str(query.get("action", "")).strip().upper()
        try:
            now_ts = int(query.get("now", 0))
        except (TypeError, ValueError):
            now_ts = 0
        bundle = self.collect_effective_rules(principal, tenant, now_ts)
        # 动作倒排索引：只需检查动作命中的规则（含 "*" 通配规则的 by_action["*"]）
        action_cands = list(bundle["by_action"].get(req_act, ()))
        action_ids = {id(r) for r in action_cands}
        for rule in bundle["by_action"].get("*", ()):
            if id(rule) not in action_ids:
                action_ids.add(id(rule))
                action_cands.append(rule)

        # 路径倒排索引：精确路径 + 逐级前缀 + 全局通配，避免遍历全部规则
        path_cands = list(bundle["by_path"].get(req_path, ()))
        # 通配前缀规则 /a/b/* 既匹配 /a/b/... 也匹配 /a/b 本身
        path_cands.extend(bundle["by_prefix"].get(req_path, ()))
        if req_path != "/":
            prefix = req_path
            while True:
                pos = prefix.rfind("/")
                if pos <= 0:
                    break
                prefix = prefix[:pos]
                path_cands.extend(bundle["by_prefix"].get(prefix, ()))
        path_cands.extend(bundle["global"])

        if len(action_cands) <= len(path_cands):
            small, other_ids = action_cands, {id(r) for r in path_cands}
        else:
            small, other_ids = path_cands, action_ids
        matched = []
        for rule in small:
            if id(rule) in other_ids and self.match_single_rule(rule, req_path, req_act):
                matched.append(rule)
                self.audit_hits += 1
        if not matched:
            return {
                "allowed": False,
                "reason": "NO_MATCH",
                "effective_priority": None,
                "matched_roles": [],
            }
        max_prio = max(r["priority"] for r in matched)
        top_group = [r for r in matched if r["priority"] == max_prio]
        deny_rules = [r for r in top_group if r["effect"] == "DENY"]
        if deny_rules:
            deny_roles = sorted({r["role"] for r in deny_rules})
            return {
                "allowed": False,
                "reason": "EXPLICIT_DENY",
                "effective_priority": max_prio,
                "matched_roles": deny_roles,
            }
        allow_roles = sorted({r["role"] for r in top_group})
        return {
            "allowed": True,
            "reason": "ALLOWED",
            "effective_priority": max_prio,
            "matched_roles": allow_roles,
        }


def compile_access_policy(roles: list, bindings: list, queries: list) -> list:
    ctx = _PolicyCompileContext(roles, bindings)
    results = []
    for q in queries or []:
        results.append(ctx.evaluate_query(q if isinstance(q, dict) else {}))
    return results
```

## BUG_07　离线多副本文档状态合并修复（缺陷修复 · 极难（Extreme））

```python
def _parse_ts(raw_ts) -> int:
    if isinstance(raw_ts, bool):
        return 0
    if isinstance(raw_ts, int):
        return raw_ts
    if isinstance(raw_ts, float):
        return int(raw_ts)
    s = str(raw_ts).strip()
    if not s:
        return 0
    try:
        return int(s)
    except ValueError:
        try:
            return int(float(s))
        except ValueError:
            return 0


class _LegacyReplicaMerger:
    def __init__(self):
        self.seen_ops = {}
        self.key_op_counts = {}
        self.audit_stream = []

    def _normalize_entry(self, raw_op):
        if not isinstance(raw_op, dict):
            return None
        op_id = str(raw_op.get("op_id", "")).strip()
        key = str(raw_op.get("key", "")).strip()
        site = str(raw_op.get("site", "")).strip()
        op_type = str(raw_op.get("type", "")).strip().upper()
        if not op_id or not key or op_type not in ("PUT", "DEL"):
            return None
        ts_num = _parse_ts(raw_op.get("ts", 0))
        return {
            "op_id": op_id,
            "site": site,
            "ts_num": ts_num,
            "key": key,
            "type": op_type,
            "value": raw_op.get("value"),
        }

    @staticmethod
    def _order_key(item):
        # 缺陷修复：全序键必须使用 int(ts)，严禁用数字字符串比较（"9" > "100" 会破坏顺序）
        return (item["ts_num"], item["site"], item["op_id"])

    @staticmethod
    def _dedup_tiebreak(item):
        # 同 op_id 重复出现但内容不一致时，用确定性规则取一条，保证输出与输入顺序无关
        return (
            item["ts_num"],
            item["site"],
            item["key"],
            item["type"],
            repr(item["value"]),
        )

    def _record_metadata(self, item) -> bool:
        op_id = item["op_id"]
        prev = self.seen_ops.get(op_id)
        if prev is not None:
            if self._dedup_tiebreak(item) > self._dedup_tiebreak(prev):
                self.seen_ops[op_id] = item
            return False
        self.seen_ops[op_id] = item
        return True

    def ingest_replica(self, entries):
        if not entries:
            return
        for raw in entries:
            item = self._normalize_entry(raw)
            if item is None:
                continue
            self._record_metadata(item)

    def _count_conflicts(self):
        total = 0
        for _k, cnt in self.key_op_counts.items():
            if cnt > 1:
                total += cnt - 1
        return total

    def finalize(self):
        # 缺陷修复：不再按到达顺序增量 apply（那样结果依赖 replicas 顺序且会让迟到旧 PUT
        # 复活已删除键），改为先去重，再对每个 key 取全局最大偏序的获胜操作。
        per_key = {}
        for op_id in sorted(self.seen_ops.keys()):
            item = self.seen_ops[op_id]
            k = item["key"]
            self.key_op_counts[k] = self.key_op_counts.get(k, 0) + 1
            self.audit_stream.append((k, op_id))
            cur = per_key.get(k)
            if cur is None or self._order_key(item) > self._order_key(cur):
                per_key[k] = item

        active_state = {}
        tombstone_index = {}
        for k, win in per_key.items():
            if win["type"] == "PUT":
                active_state[k] = win["value"]
            else:
                tombstone_index[k] = (win["ts_num"], win["site"])

        sorted_state = {k: active_state[k] for k in sorted(active_state)}
        sorted_tombs = {k: tombstone_index[k] for k in sorted(tombstone_index)}
        return {
            "state": sorted_state,
            "tombstones": sorted_tombs,
            "applied_count": len(self.seen_ops),
            "conflicts": self._count_conflicts(),
        }


def _validate_replica_matrix(replicas):
    if not isinstance(replicas, list):
        return []
    cleaned = []
    for bucket in replicas:
        if isinstance(bucket, list):
            cleaned.append(bucket)
    return cleaned


def sync_crdt_document(replicas: list) -> dict:
    matrix = _validate_replica_matrix(replicas)
    merger = _LegacyReplicaMerger()
    for replica_ops in matrix:
        merger.ingest_replica(replica_ops)
    return merger.finalize()
```

## BUG_08　嵌套工作流依赖与重试编排修复（缺陷修复 · 极难（Extreme））

```python
class _LegacyWorkflowEngine:
    def __init__(self, job_specs, outcomes, max_ticks):
        self.specs = {}
        self.outcomes = outcomes or {}
        try:
            self.max_ticks = max(0, int(max_ticks))
        except (TypeError, ValueError):
            self.max_ticks = 0
        self.state = {}
        self.attempts_used = {}
        self.deps_of = {}
        self.rev_deps = {}
        self.history = []
        self.tick = 0
        self._load_specs(job_specs)

    @staticmethod
    def _parse_dep(raw_dep):
        if isinstance(raw_dep, str):
            return (raw_dep.strip(), "HARD")
        if isinstance(raw_dep, dict):
            did = str(raw_dep.get("id", "")).strip()
            mode = str(raw_dep.get("mode", "HARD")).strip().upper()
            if mode not in ("HARD", "SOFT"):
                mode = "HARD"
            return (did, mode)
        return ("", "HARD")

    def _load_specs(self, job_specs):
        for raw in job_specs or []:
            if not isinstance(raw, dict):
                continue
            jid = str(raw.get("id", "")).strip()
            if not jid:
                continue
            try:
                mr = max(0, int(raw.get("max_retries", 0)))
            except (TypeError, ValueError):
                mr = 0
            try:
                prio = int(raw.get("priority", 0))
            except (TypeError, ValueError):
                prio = 0
            parsed_deps = []
            for d in raw.get("deps", []) or []:
                did, mode = self._parse_dep(d)
                if did:
                    parsed_deps.append((did, mode))
                    self.rev_deps.setdefault(did, []).append((jid, mode))
            self.specs[jid] = {
                "id": jid,
                "max_retries": mr,
                "priority": prio,
            }
            self.deps_of[jid] = parsed_deps
            self.state[jid] = "PENDING"
            self.attempts_used[jid] = 0

    def _cascade_skip_downstream(self, failed_id):
        """级联跳过：仅沿 HARD 依赖边传播，且仅当上游已进入 FAILED / SKIPPED 终态时触发。

        缺陷修复 1：SOFT 依赖绝不参与级联——软依赖失败/被跳过时下游仍须正常排队运行。
        缺陷修复 2：只在本任务重试次数耗尽、正式进入终态后才调用，绝不在尚可重试时
        提前把下游硬依赖任务标为 SKIPPED。
        """
        queue = [failed_id]
        visited = set()
        while queue:
            cur = queue.pop(0)
            if cur in visited:
                continue
            visited.add(cur)
            for child_id, mode in self.rev_deps.get(cur, []):
                if mode != "HARD":
                    continue
                if self.state.get(child_id) in ("PENDING", "RETRYING"):
                    self.state[child_id] = "SKIPPED"
                    queue.append(child_id)

    def _propagate_all_skips(self):
        changed = True
        while changed:
            changed = False
            for jid, deps in self.deps_of.items():
                if self.state[jid] not in ("PENDING", "RETRYING"):
                    continue
                for did, mode in deps:
                    if mode != "HARD":
                        continue
                    d_state = self.state.get(did)
                    if d_state in ("FAILED", "SKIPPED"):
                        self.state[jid] = "SKIPPED"
                        changed = True
                        break

    def _is_job_ready(self, jid):
        st = self.state[jid]
        if st not in ("PENDING", "RETRYING"):
            return False
        for did, mode in self.deps_of[jid]:
            if did not in self.state:
                return False
            dst = self.state[did]
            if mode == "HARD":
                if dst != "COMPLETED":
                    return False
            else:
                if dst not in ("COMPLETED", "FAILED", "SKIPPED"):
                    return False
        return True

    def _pick_next_ready(self):
        candidates = []
        for jid in self.specs:
            if self._is_job_ready(jid):
                candidates.append((-self.specs[jid]["priority"], jid))
        if not candidates:
            return None
        candidates.sort()
        return candidates[0][1]

    def _execute_one_attempt(self, jid):
        idx = self.attempts_used[jid]
        self.attempts_used[jid] = idx + 1
        self.tick += 1
        outcomes_list = self.outcomes.get(jid, []) or []
        ok = bool(outcomes_list[idx]) if idx < len(outcomes_list) else False
        if ok:
            self.state[jid] = "COMPLETED"
            self.history.append((self.tick, jid, "OK"))
            return
        self.history.append((self.tick, jid, "FAIL"))
        if self.attempts_used[jid] < 1 + self.specs[jid]["max_retries"]:
            # 仍可重试：保持非终态 RETRYING，绝不触发下游级联跳过
            self.state[jid] = "RETRYING"
            return
        self.state[jid] = "FAILED"
        self._cascade_skip_downstream(jid)
        self._propagate_all_skips()

    def run(self):
        while self.tick < self.max_ticks:
            self._propagate_all_skips()
            nxt = self._pick_next_ready()
            if nxt is None:
                break
            self._execute_one_attempt(nxt)
        completed = sorted(j for j, s in self.state.items() if s == "COMPLETED")
        failed = sorted(j for j, s in self.state.items() if s == "FAILED")
        skipped = sorted(j for j, s in self.state.items() if s == "SKIPPED")
        return {
            "completed": completed,
            "failed": failed,
            "skipped": skipped,
            "history": self.history,
            "total_ticks": self.tick,
        }


def _normalize_legacy_jobs(jobs):
    if not isinstance(jobs, list):
        return []
    cleaned = []
    seen = set()
    for item in jobs:
        if not isinstance(item, dict) or "id" not in item:
            continue
        jid = str(item.get("id", "")).strip()
        if jid and jid not in seen:
            seen.add(jid)
            cleaned.append(item)
    return cleaned


def schedule_cron_jobs_legacy(jobs: list, attempts_outcomes: dict, max_global_ticks: int) -> dict:
    normalized = _normalize_legacy_jobs(jobs)
    engine = _LegacyWorkflowEngine(normalized, attempts_outcomes, max_global_ticks)
    return engine.run()
```

## BUG_09　冷链装箱温区交集与运费分摊修复（缺陷修复 · 极难（Extreme））

```python
class _ColdChainBinTracker:
    def __init__(self, spec):
        self.cid = str(spec["cid"])
        self.max_weight = float(spec["max_weight"])
        self.max_volume = float(spec["max_volume"])
        self.base_min_temp = int(spec["min_temp"])
        self.base_max_temp = int(spec["max_temp"])
        self.freight_cost = float(spec["freight_cost"])
        self.used_weight = 0.0
        self.used_volume = 0.0
        self.eff_min = self.base_min_temp
        self.eff_max = self.base_max_temp
        self.packed_items = []
        self.packed_skus = []

    def can_fit(self, item) -> bool:
        w = float(item["weight"])
        v = float(item["volume"])
        if w <= 0 or v <= 0:
            return False
        imin = int(item["min_temp"])
        imax = int(item["max_temp"])
        if imin > imax:
            return False
        if self.used_weight + w > self.max_weight + 1e-9:
            return False
        if self.used_volume + v > self.max_volume + 1e-9:
            return False
        # 缺陷 1 修复：必须与箱子「当前有效温区交集」比对，而非箱体初始温区或首件温区。
        # 保证同箱内所有物品与箱体的公共温区交集始终非空。
        if max(self.eff_min, imin) > min(self.eff_max, imax):
            return False
        return True

    def add_item(self, item) -> None:
        w = float(item["weight"])
        v = float(item["volume"])
        imin = int(item["min_temp"])
        imax = int(item["max_temp"])
        self.used_weight += w
        self.used_volume += v
        # 缺陷 2 修复：直接保存物品对象本身，杜绝「排序位置索引 vs 原始索引」张冠李戴
        self.packed_items.append(item)
        self.packed_skus.append(str(item["sku"]))
        self.eff_min = max(self.eff_min, imin)
        self.eff_max = min(self.eff_max, imax)


class _LegacyColdChainPlanner:
    def __init__(self, items, containers):
        self.raw_items = list(items or [])
        self.bins = []
        for c in containers or []:
            if int(c["min_temp"]) <= int(c["max_temp"]):
                self.bins.append(_ColdChainBinTracker(c))
        self.sorted_work = []
        self.unassigned_skus = []
        self.alloc_by_sku = {}

    def _prepare_sorted_queue(self):
        indexed = []
        for pos, it in enumerate(self.raw_items):
            indexed.append((pos, it))
        indexed.sort(
            key=lambda pair: (
                -float(pair[1]["weight"]),
                -float(pair[1]["volume"]),
                str(pair[1]["sku"]),
            )
        )
        self.sorted_work = indexed

    def _pack_all(self):
        for _pos, it in self.sorted_work:
            placed = False
            for tracker in self.bins:
                if tracker.can_fit(it):
                    tracker.add_item(it)
                    placed = True
                    break
            if not placed:
                self.unassigned_skus.append(str(it["sku"]))

    def _compute_freight_shares(self):
        for tracker in self.bins:
            if not tracker.packed_items:
                continue
            total_w = tracker.used_weight
            running = 0.0
            count = len(tracker.packed_items)
            for i, item in enumerate(tracker.packed_items):
                sku = str(item["sku"])
                if i == count - 1:
                    share = round(tracker.freight_cost - running, 4)
                else:
                    share = round(
                        tracker.freight_cost * (float(item["weight"]) / total_w), 4
                    )
                    running += share
                self.alloc_by_sku[sku] = (tracker.cid, share)

    def _build_loads_report(self):
        loads = {}
        total_freight = 0.0
        for tracker in self.bins:
            if tracker.packed_skus:
                total_freight += tracker.freight_cost
            loads[tracker.cid] = {
                "skus": list(tracker.packed_skus),
                "used_weight": round(tracker.used_weight, 4),
                "used_volume": round(tracker.used_volume, 4),
                "effective_temp_range": (tracker.eff_min, tracker.eff_max),
            }
        return loads, round(total_freight, 4)

    def execute(self):
        self._prepare_sorted_queue()
        self._pack_all()
        self._compute_freight_shares()
        loads, total_freight = self._build_loads_report()
        assignments = []
        for sku in sorted(self.alloc_by_sku):
            cid, cost = self.alloc_by_sku[sku]
            assignments.append({"sku": sku, "cid": cid, "allocated_freight": cost})
        return {
            "assignments": assignments,
            "unassigned": sorted(self.unassigned_skus),
            "container_loads": loads,
            "total_freight": total_freight,
        }


def _audit_item_payload(items):
    clean = []
    for row in items or []:
        if not isinstance(row, dict) or "sku" not in row:
            continue
        if "weight" in row and "volume" in row:
            clean.append(row)
    return clean


def _audit_container_payload(containers):
    clean = []
    for row in containers or []:
        if not isinstance(row, dict) or "cid" not in row:
            continue
        if "max_weight" in row and "max_volume" in row:
            clean.append(row)
    return clean


def pack_shipping_containers(items: list, containers: list) -> dict:
    checked_items = _audit_item_payload(items)
    checked_bins = _audit_container_payload(containers)
    planner = _LegacyColdChainPlanner(checked_items, checked_bins)
    return planner.execute()
```

## BUG_10　事件溯源快照恢复与幂等重放修复（缺陷修复 · 极难（Extreme））

```python
class _EventJournalState:
    def __init__(self, snapshot):
        self.last_seq = 0
        self.balances = {}
        self.seen_keys = set()
        self.applied_seqs = []
        self.deduped_keys = []
        self.rejected_seqs = []
        self.pending_buffer = {}
        self._restore(snapshot)

    def _restore(self, snapshot):
        if not snapshot or not isinstance(snapshot, dict):
            return
        try:
            self.last_seq = int(snapshot.get("last_seq", 0))
        except (TypeError, ValueError):
            self.last_seq = 0
        raw_bal = snapshot.get("balances", {}) or {}
        if isinstance(raw_bal, dict):
            for acct, val in raw_bal.items():
                try:
                    self.balances[str(acct)] = int(val)
                except (TypeError, ValueError):
                    self.balances[str(acct)] = 0
        # 缺陷 1 修复：快照的幂等集合必须全量继承，
        # 否则重试事件（更高 seq 但 key 已记录）会被重复入账。
        self.seen_keys = set()
        raw_keys = snapshot.get("seen_keys", []) or []
        if isinstance(raw_keys, (list, tuple, set)):
            for k in raw_keys:
                ks = str(k).strip()
                if ks:
                    self.seen_keys.add(ks)

    def _record_stale_event(self, ev):
        key = str(ev.get("idempotency_key", "")).strip()
        if key and key in self.seen_keys:
            self.deduped_keys.append(key)

    def _apply_ordered_event(self, ev):
        seq = int(ev["seq"])
        key = str(ev.get("idempotency_key", "")).strip()
        acct = str(ev.get("account", "")).strip()
        try:
            delta = int(ev.get("delta", 0))
        except (TypeError, ValueError):
            delta = 0
        kind = str(ev.get("kind", "")).strip().upper()
        if key and key in self.seen_keys:
            self.deduped_keys.append(key)
            self.last_seq = seq
            return
        if key:
            self.seen_keys.add(key)
        cur_bal = self.balances.get(acct, 0)
        accepted = True
        if kind == "DEPOSIT":
            if delta >= 0:
                self.balances[acct] = cur_bal + delta
            else:
                accepted = False
        elif kind == "WITHDRAW":
            if delta < 0 and cur_bal + delta >= 0:
                self.balances[acct] = cur_bal + delta
            else:
                accepted = False
        elif kind == "ADJUST":
            self.balances[acct] = cur_bal + delta
        else:
            accepted = False
        self.applied_seqs.append(seq)
        if not accepted:
            self.rejected_seqs.append(seq)
        self.last_seq = seq

    def _drain_contiguous(self):
        while (self.last_seq + 1) in self.pending_buffer:
            nxt = self.pending_buffer.pop(self.last_seq + 1)
            self._apply_ordered_event(nxt)

    def process_event(self, ev):
        try:
            seq = int(ev.get("seq", 0))
        except (TypeError, ValueError):
            return
        if seq <= self.last_seq:
            self._record_stale_event(ev)
            return
        if seq == self.last_seq + 1:
            self._apply_ordered_event(ev)
            self._drain_contiguous()
            return
        # 缺陷 2 修复：乱序事件只进待定缓冲区，绝不因积压超过 max_reorder_window
        # 就越过缺口强行应用高序号事件（那会破坏严格无缺口连续重放）。
        if seq not in self.pending_buffer:
            self.pending_buffer[seq] = ev

    def export_state(self):
        return {
            "last_seq": self.last_seq,
            "balances": {k: self.balances[k] for k in sorted(self.balances)},
            "applied_seqs": list(self.applied_seqs),
            "deduped_keys": list(self.deduped_keys),
            "rejected_seqs": list(self.rejected_seqs),
            "stalled_seqs": sorted(self.pending_buffer.keys()),
        }


def _sanitize_event_stream(events):
    cleaned = []
    for ev in events or []:
        if not isinstance(ev, dict):
            continue
        if "seq" not in ev:
            continue
        try:
            int(ev["seq"])
        except (TypeError, ValueError):
            continue
        cleaned.append(ev)
    return cleaned


def _normalize_window_limit(max_reorder_window):
    try:
        w = int(max_reorder_window)
    except (TypeError, ValueError):
        w = 1
    return max(1, w)


def replay_event_store(snapshot, events: list, max_reorder_window: int) -> dict:
    journal = _EventJournalState(snapshot)
    _normalize_window_limit(max_reorder_window)
    stream = _sanitize_event_stream(events)
    for ev in stream:
        journal.process_event(ev)
    return journal.export_state()
```

## ENG_01　流式多行堆栈日志解析与脱敏（工程实践 · 困难（Hard））

```python
import re
from typing import Iterable

_HEADER = re.compile(
    r"^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z)\s+(INFO|WARN|ERROR|DEBUG)\s+"
    r"\[([A-Za-z0-9_.-]+)\]\s+(.*)$"
)
_FIELD = re.compile(r'(?<![^\s])([A-Za-z0-9_.-]+)=("(?:[^"\\]|\\.)*"|[^\s]+)')


def _unescape(s: str) -> str:
    out = []
    i = 0
    n = len(s)
    while i < n:
        ch = s[i]
        if ch == "\\" and i + 1 < n and s[i + 1] in ('"', "\\"):
            out.append(s[i + 1])
            i += 2
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def parse_multiline_logs(
    lines: Iterable[str],
    max_stack_lines: int = 50,
    redact_keys: set[str] | None = None,
) -> list[dict]:
    if max_stack_lines is None or max_stack_lines < 0:
        max_stack_lines = 0

    redact = set()
    if redact_keys:
        redact = {str(k).lower() for k in redact_keys}

    records: list[dict] = []
    cur = None

    for raw in lines:
        body = raw.rstrip("\r\n")
        m = _HEADER.match(body)
        if m:
            ts, level, logger, raw_msg = m.group(1), m.group(2), m.group(3), m.group(4)

            matches = list(_FIELD.finditer(raw_msg))
            fields: dict[str, str] = {}
            for fm in matches:
                key = fm.group(1)
                rawv = fm.group(2)
                if len(rawv) >= 2 and rawv[0] == '"' and rawv[-1] == '"':
                    val = _unescape(rawv[1:-1])
                else:
                    val = rawv
                if key.lower() in redact:
                    val = "***"
                fields[key] = val

            if redact and matches:
                parts = []
                last = 0
                for fm in matches:
                    if fm.group(1).lower() in redact:
                        parts.append(raw_msg[last:fm.start()])
                        parts.append(fm.group(1) + "=***")
                        last = fm.end()
                parts.append(raw_msg[last:])
                message = "".join(parts)
            else:
                message = raw_msg

            cur = {
                "ts": ts,
                "level": level,
                "logger": logger,
                "message": message,
                "fields": fields,
                "stack": [],
                "truncated": False,
                "dropped_lines": 0,
            }
            records.append(cur)
        else:
            if cur is None:
                continue
            if len(cur["stack"]) < max_stack_lines:
                cur["stack"].append(body)
            else:
                cur["truncated"] = True
                cur["dropped_lines"] += 1

    return records
```

## ENG_02　TOML子集解析与模式校验（工程实践 · 困难（Hard））

```python
import re

_BARE = re.compile(r"[A-Za-z0-9_-]+")
_NUM = re.compile(r"[+-]?[0-9][0-9_]*(?:\.[0-9][0-9_]*)?")


class _ParseError(Exception):
    pass


def _skip_ws(s, i):
    n = len(s)
    while i < n and s[i] in " \t":
        i += 1
    return i


def _parse_quoted(s, i):
    ch = s[i]
    n = len(s)
    if ch == '"':
        i += 1
        buf = []
        while True:
            if i >= n:
                raise _ParseError("未闭合的双引号字符串")
            c = s[i]
            if c == "\\":
                if i + 1 >= n:
                    raise _ParseError("未闭合的双引号字符串")
                nx = s[i + 1]
                if nx == "n":
                    buf.append("\n")
                elif nx == "t":
                    buf.append("\t")
                elif nx == '"':
                    buf.append('"')
                elif nx == "\\":
                    buf.append("\\")
                else:
                    raise _ParseError("非法转义序列 \\" + nx)
                i += 2
            elif c == '"':
                i += 1
                break
            else:
                buf.append(c)
                i += 1
        return "".join(buf), i
    j = s.find("'", i + 1)
    if j == -1:
        raise _ParseError("未闭合的单引号字符串")
    return s[i + 1:j], j + 1


def _parse_value(s, i):
    n = len(s)
    i = _skip_ws(s, i)
    if i >= n:
        raise _ParseError("缺少值")
    c = s[i]

    if c == '"' or c == "'":
        return _parse_quoted(s, i)

    if c == "[":
        i += 1
        arr = []
        while True:
            i = _skip_ws(s, i)
            if i >= n:
                raise _ParseError("数组括号未闭合")
            if s[i] == "]":
                i += 1
                break
            v, i = _parse_value(s, i)
            arr.append(v)
            i = _skip_ws(s, i)
            if i >= n:
                raise _ParseError("数组括号未闭合")
            if s[i] == ",":
                i += 1
                continue
            if s[i] == "]":
                i += 1
                break
            raise _ParseError("数组元素之间缺少逗号")
        return arr, i

    m = _NUM.match(s, i)
    if m:
        tok = m.group(0)
        j = m.end()
        if j < n and s[j] not in " \t,]":
            raise _ParseError("非法值 " + s[i:j + 1])
        clean = tok.replace("_", "")
        if "." in clean:
            return float(clean), j
        return int(clean), j

    if s.startswith("true", i):
        j = i + 4
        if j >= n or s[j] in " \t,]":
            return True, j
        raise _ParseError("非法值 " + s[i:j + 1])
    if s.startswith("false", i):
        j = i + 5
        if j >= n or s[j] in " \t,]":
            return False, j
        raise _ParseError("非法值 " + s[i:j + 1])

    raise _ParseError("非法值 " + s[i:i + 12])


def _parse_keypath(s, i):
    segs = []
    n = len(s)
    while True:
        i = _skip_ws(s, i)
        if i < n and (s[i] == '"' or s[i] == "'"):
            seg, i = _parse_quoted(s, i)
            segs.append(seg)
        else:
            m = _BARE.match(s, i)
            if not m:
                raise _ParseError("非法键名")
            segs.append(m.group(0))
            i = m.end()
        i = _skip_ws(s, i)
        if i < n and s[i] == ".":
            i += 1
            continue
        break
    if not segs:
        raise _ParseError("非法键名")
    return segs, i


def _strip_comment(line):
    out = []
    i = 0
    n = len(line)
    while i < n:
        ch = line[i]
        if ch == '"':
            out.append(ch)
            i += 1
            while i < n:
                if line[i] == "\\" and i + 1 < n:
                    out.append(line[i])
                    out.append(line[i + 1])
                    i += 2
                elif line[i] == '"':
                    out.append(line[i])
                    i += 1
                    break
                else:
                    out.append(line[i])
                    i += 1
            continue
        if ch == "'":
            out.append(ch)
            i += 1
            while i < n:
                out.append(line[i])
                if line[i] == "'":
                    i += 1
                    break
                i += 1
            continue
        if ch == "#":
            break
        out.append(ch)
        i += 1
    return "".join(out)


def _walk_create(data, segs, errors, lineno, what):
    node = data
    for seg in segs[:-1]:
        if seg not in node:
            node[seg] = {}
        elif not isinstance(node[seg], dict):
            errors.append(f"第 {lineno} 行：{what} '{seg}' 覆盖了已有的非字典键")
            return None
        node = node[seg]
    return node


def _leaf_paths(data, prefix, out):
    for k, v in data.items():
        p = prefix + [str(k)]
        if isinstance(v, dict):
            _leaf_paths(v, p, out)
        else:
            out.append(".".join(p))


def validate_toml_schema(config_text: str, schema: dict[str, dict]) -> dict:
    data: dict = {}
    errors: list[str] = []
    declared_sections = set()
    cur = data

    for lineno, raw in enumerate(config_text.splitlines(), start=1):
        line = _strip_comment(raw).strip()
        if not line:
            continue

        if line.startswith("["):
            try:
                segs, i = _parse_keypath(line, 1)
                i = _skip_ws(line, i)
                if i >= len(line) or line[i] != "]":
                    raise _ParseError("节头括号未闭合")
                if _skip_ws(line, i + 1) != len(line):
                    raise _ParseError("节头之后存在多余内容")
            except _ParseError as e:
                errors.append(f"第 {lineno} 行：{e.msg}")
                continue

            if any(not s for s in segs):
                errors.append(f"第 {lineno} 行：节名包含空段")
                continue

            key = tuple(segs)
            if key in declared_sections:
                errors.append(f"第 {lineno} 行：重复声明节头 [{'.'.join(segs)}]")
                continue

            node = _walk_create(data, segs, errors, lineno, "节名")
            if node is None:
                continue
            last = segs[-1]
            if last in node and not isinstance(node[last], dict):
                errors.append(f"第 {lineno} 行：节名覆盖了已有的非字典键 '{last}'")
                continue
            if last not in node:
                node[last] = {}
            declared_sections.add(key)
            cur = node[last]
            continue

        try:
            segs, i = _parse_keypath(line, 0)
            i = _skip_ws(line, i)
            if i >= len(line) or line[i] != "=":
                raise _ParseError("缺少 '='")
            val, j = _parse_value(line, i + 1)
            if _skip_ws(line, j) != len(line):
                raise _ParseError("键值对之后存在多余内容")
        except _ParseError as e:
            errors.append(f"第 {lineno} 行：{e.msg}")
            continue

        node = _walk_create(cur, segs, errors, lineno, "键名")
        if node is None:
            continue
        last = segs[-1]
        if last in node:
            errors.append(f"第 {lineno} 行：重复定义键 '{'.'.join(segs)}'")
            continue
        node[last] = val

    # ---------- Schema 校验 ----------
    for path, spec in schema.items():
        segs = path.split(".")
        node = data
        missing = False
        for seg in segs:
            if isinstance(node, dict) and seg in node:
                node = node[seg]
            else:
                missing = True
                break

        if missing:
            if "default" in spec:
                parent = data
                for seg in segs[:-1]:
                    if seg not in parent or not isinstance(parent[seg], dict):
                        parent[seg] = {}
                    parent = parent[seg]
                parent[segs[-1]] = spec["default"]
                node = spec["default"]
            elif spec.get("required", False):
                errors.append(f"缺少必填配置项 '{path}'")
                continue
            else:
                continue

        t = spec.get("type")
        if t is not None:
            ok = True
            if t == "str":
                ok = isinstance(node, str)
            elif t == "int":
                ok = isinstance(node, int) and not isinstance(node, bool)
            elif t == "float":
                ok = isinstance(node, float)
            elif t == "bool":
                ok = isinstance(node, bool)
            elif t == "list":
                ok = isinstance(node, list)
            if not ok:
                errors.append(f"配置项 '{path}' 类型应为 {t}")
                continue

        if "min" in spec or "max" in spec:
            if isinstance(node, (int, float)) and not isinstance(node, bool):
                if "min" in spec and node < spec["min"]:
                    errors.append(f"配置项 '{path}' 小于最小值 {spec['min']}")
                if "max" in spec and node > spec["max"]:
                    errors.append(f"配置项 '{path}' 大于最大值 {spec['max']}")
            elif isinstance(node, (str, list)):
                ln = len(node)
                if "min" in spec and ln < spec["min"]:
                    errors.append(f"配置项 '{path}' 长度小于最小值 {spec['min']}")
                if "max" in spec and ln > spec["max"]:
                    errors.append(f"配置项 '{path}' 长度大于最大值 {spec['max']}")

        if "choices" in spec:
            ch = spec["choices"]
            try:
                allowed = list(ch)
            except TypeError:
                allowed = [ch]
            if node not in allowed:
                errors.append(f"配置项 '{path}' 的值不在允许集合中")

    leaves: list[str] = []
    _leaf_paths(data, [], leaves)
    known = set(schema.keys())
    unknown_keys = sorted(p for p in leaves if p not in known)

    return {
        "valid": len(errors) == 0,
        "data": data,
        "errors": errors,
        "unknown_keys": unknown_keys,
    }
```

## ENG_03　订单多状态幂等事务状态机（工程实践 · 困难（Hard））

```python
def run_order_fsm(orders: dict[str, dict], commands: list[dict]) -> dict:
    state = {}
    for oid, o in orders.items():
        state[oid] = {
            "state": o["state"],
            "amount": o["amount"],
            "paid": o["paid"],
            "refunded": o["refunded"],
            "version": o["version"],
            "pending": 0,
            "base": None,
        }

    seen = set()
    results = []

    for cmd in commands:
        cid = cmd.get("cmd_id")
        oid = cmd.get("order_id")
        event = cmd.get("event")
        payload = cmd.get("payload")
        if not isinstance(payload, dict):
            payload = {}
        exp = cmd.get("expected_version")

        if cid in seen:
            o = state.get(oid)
            if o is None:
                results.append({"cmd_id": cid, "status": "IDEMPOTENT_HIT",
                                "state": None, "version": None})
            else:
                results.append({"cmd_id": cid, "status": "IDEMPOTENT_HIT",
                                "state": o["state"], "version": o["version"]})
            continue
        seen.add(cid)

        o = state.get(oid)
        if o is None:
            results.append({"cmd_id": cid, "status": "NOT_FOUND",
                            "state": None, "version": None})
            continue

        if exp is not None and exp != o["version"]:
            results.append({"cmd_id": cid, "status": "CONFLICT",
                            "state": o["state"], "version": o["version"]})
            continue

        st = o["state"]
        status = "INVALID_TRANSITION"

        if event == "PAY":
            if st == "CREATED":
                amt = payload.get("amount", 0)
                if isinstance(amt, bool) or not isinstance(amt, (int, float)) or not (amt > 0):
                    status = "GUARD_FAILED"
                else:
                    o["paid"] += amt
                    o["version"] += 1
                    if o["paid"] >= o["amount"]:
                        o["state"] = "PAID"
                        status = "OK"
                    else:
                        status = "PARTIAL_PAY"

        elif event == "CANCEL":
            if st == "CREATED":
                if o["paid"] != 0:
                    status = "GUARD_FAILED"
                else:
                    o["state"] = "CANCELLED"
                    o["version"] += 1
                    status = "OK"

        elif event == "PACK":
            if st == "PAID":
                o["state"] = "PACKED"
                o["version"] += 1
                status = "OK"

        elif event == "SHIP":
            if st == "PACKED":
                tr = payload.get("tracking")
                if not isinstance(tr, str) or not tr.strip():
                    status = "GUARD_FAILED"
                else:
                    o["state"] = "SHIPPED"
                    o["version"] += 1
                    status = "OK"

        elif event == "DELIVER":
            if st == "SHIPPED":
                o["state"] = "DELIVERED"
                o["version"] += 1
                status = "OK"

        elif event == "REQUEST_REFUND":
            if st in ("PAID", "PACKED", "DELIVERED", "PARTIAL_REFUNDED"):
                amt = payload.get("amount", 0)
                if isinstance(amt, bool) or not isinstance(amt, (int, float)) \
                        or not (0 < amt <= o["paid"] - o["refunded"]):
                    status = "GUARD_FAILED"
                else:
                    o["base"] = st
                    o["pending"] = amt
                    o["state"] = "REFUNDING"
                    o["version"] += 1
                    status = "OK"

        elif event == "APPROVE_REFUND":
            if st == "REFUNDING":
                o["refunded"] += o["pending"]
                o["pending"] = 0
                o["base"] = None
                o["state"] = "REFUNDED" if o["refunded"] >= o["paid"] else "PARTIAL_REFUNDED"
                o["version"] += 1
                status = "OK"

        elif event == "REJECT_REFUND":
            if st == "REFUNDING":
                o["pending"] = 0
                if o["base"] is not None:
                    o["state"] = o["base"]
                o["base"] = None
                o["version"] += 1
                status = "OK"

        results.append({"cmd_id": cid, "status": status,
                        "state": o["state"], "version": o["version"]})

    out = {}
    for oid, o in state.items():
        out[oid] = {
            "state": o["state"],
            "amount": o["amount"],
            "paid": o["paid"],
            "refunded": o["refunded"],
            "version": o["version"],
        }

    return {"orders": out, "results": results}
```

## ENG_04　分层滑窗与全局熔断限流器（工程实践 · 困难（Hard））

```python
from collections import deque


def simulate_distributed_limiter(policies: dict[str, dict], global_cap: tuple[int, int], requests: list[dict]) -> list[dict]:
    g_window, g_limit = global_cap

    tenant_dq: dict[str, deque] = {}
    tenant_used: dict[str, int] = {}
    burst_avail: dict[str, int] = {}
    g_dq: deque = deque()
    g_used = 0

    out = []

    for req in requests:
        ts = req["ts"]
        tenant = req["tenant"]
        route = req["route"]

        policy = policies.get(tenant)
        if policy is None:
            policy = policies.get("default")
        if policy is None:
            out.append({"ts": ts, "tenant": tenant, "route": route, "allowed": False,
                        "blocked_by": "NO_POLICY", "remaining_tenant": 0, "retry_after_ms": -1})
            continue

        w = policy["window_ms"]
        limit = policy["limit"]
        burst = policy["burst"]

        dq = tenant_dq.get(tenant)
        if dq is None:
            dq = deque()
            tenant_dq[tenant] = dq
        used = tenant_used.get(tenant, 0)

        cutoff = ts - w
        while dq and dq[0][0] <= cutoff:
            used -= dq.popleft()[1]
        tenant_used[tenant] = used

        gcut = ts - g_window
        while g_dq and g_dq[0][0] <= gcut:
            g_used -= g_dq.popleft()[1]

        ba = burst_avail.get(tenant, burst)
        if used == 0:
            ba = burst
        burst_avail[tenant] = ba

        cost = policy.get("cost_map", {}).get(route, 1)

        if cost > limit + burst or cost > g_limit:
            out.append({"ts": ts, "tenant": tenant, "route": route, "allowed": False,
                        "blocked_by": "EXCEEDS_MAX_COST",
                        "remaining_tenant": max(0, limit - used) + ba,
                        "retry_after_ms": -1})
            continue

        already_over = max(0, used - limit)
        new_over = max(0, used + cost - limit)
        delta = new_over - already_over

        tenant_ok = delta <= ba
        global_ok = g_used + cost <= g_limit

        if tenant_ok and global_ok:
            dq.append((ts, cost))
            tenant_used[tenant] = used + cost
            g_dq.append((ts, cost))
            g_used += cost
            burst_avail[tenant] = ba - delta
            out.append({"ts": ts, "tenant": tenant, "route": route, "allowed": True,
                        "blocked_by": None, "retry_after_ms": 0,
                        "remaining_tenant": max(0, limit - (used + cost)) + (ba - delta)})
            continue

        blocked_by = "TENANT" if not tenant_ok else "GLOBAL"

        # ---- 租户侧重试时间 ----
        dt1 = None
        if used + cost <= limit + ba:
            dt1 = 0
        else:
            removed = 0
            for (t, c) in dq:
                removed += c
                if used - removed + cost <= limit + ba:
                    dt1 = t + w - ts
                    break

        dt2 = (dq[-1][0] + w - ts) if dq else 0

        if dt1 is None:
            dt_tenant = dt2
        else:
            dt_tenant = dt1 if dt1 < dt2 else dt2

        # ---- 全局侧重试时间 ----
        if g_used + cost <= g_limit:
            dt_global = 0
        else:
            dt_global = None
            removed = 0
            for (t, c) in g_dq:
                removed += c
                if g_used - removed + cost <= g_limit:
                    dt_global = t + g_window - ts
                    break
            if dt_global is None:
                dt_global = 0

        retry = dt_tenant if dt_tenant > dt_global else dt_global

        out.append({"ts": ts, "tenant": tenant, "route": route, "allowed": False,
                    "blocked_by": blocked_by,
                    "remaining_tenant": max(0, limit - used) + ba,
                    "retry_after_ms": retry})

    return out
```

## ENG_05　分片LRU-TTL缓存模拟器（工程实践 · 极难（Extreme））

```python
from collections import OrderedDict


def run_sharded_lru_ttl_cache(num_shards: int, shard_capacity: int, default_ttl_ms: int, ops: list[dict]) -> dict:
    shards = [OrderedDict() for _ in range(num_shards)]
    get_results: list = []
    hits = 0
    misses = 0
    evictions = 0
    expirations = 0

    def shard_of(key: str) -> int:
        return sum(b * (idx + 1) for idx, b in enumerate(key.encode("utf-8"))) % num_shards

    for op in ops:
        kind = op["op"]
        ts = op["ts"]

        if kind == "PURGE_EXPIRED":
            for sh in shards:
                dead = [k for k, (_v, e) in sh.items() if ts >= e]
                for k in dead:
                    del sh[k]
                    expirations += 1
            continue

        key = op["key"]
        sh = shards[shard_of(key)]
        cur = sh.get(key)

        if kind == "SET":
            if cur is not None and ts >= cur[1]:
                del sh[key]
                expirations += 1
                cur = None

            ttl = default_ttl_ms if op.get("ttl_ms") is None else int(op["ttl_ms"])

            if ttl <= 0 or shard_capacity <= 0:
                if cur is not None:
                    del sh[key]
                continue

            if cur is not None:
                sh[key] = (op.get("value"), ts + ttl)
                sh.move_to_end(key)
                continue

            if len(sh) >= shard_capacity:
                dead = [k for k, (_v, e) in sh.items() if ts >= e]
                for k in dead:
                    del sh[k]
                    expirations += 1
                if len(sh) >= shard_capacity:
                    sh.popitem(last=False)
                    evictions += 1

            sh[key] = (op.get("value"), ts + ttl)

        elif kind == "GET":
            if cur is None:
                misses += 1
                get_results.append(None)
            elif ts >= cur[1]:
                del sh[key]
                expirations += 1
                misses += 1
                get_results.append(None)
            else:
                hits += 1
                sh.move_to_end(key)
                get_results.append(cur[0])

        elif kind == "DEL":
            if cur is None:
                pass
            elif ts >= cur[1]:
                del sh[key]
                expirations += 1
            else:
                del sh[key]

    return {
        "get_results": get_results,
        "hits": hits,
        "misses": misses,
        "evictions": evictions,
        "expirations": expirations,
        "shard_sizes": [len(sh) for sh in shards],
    }
```

## ENG_06　跨时区夏令时Cron推算引擎（工程实践 · 极难（Extreme））

```python
import datetime


def _parse_iso(s: str) -> datetime.datetime:
    return datetime.datetime(int(s[0:4]), int(s[5:7]), int(s[8:10]),
                             int(s[11:13]), int(s[14:16]), int(s[17:19]))


def _fmt(dt: datetime.datetime) -> str:
    return "%04d-%02d-%02dT%02d:%02d:%02dZ" % (dt.year, dt.month, dt.day,
                                               dt.hour, dt.minute, dt.second)


def _parse_field(spec: str, lo: int, hi: int) -> set:
    vals = set()
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        step = 1
        if "/" in part:
            base, st = part.split("/", 1)
            step = int(st)
        else:
            base = part
        if base == "*":
            a, b = lo, hi
        elif "-" in base:
            a_s, b_s = base.split("-", 1)
            a, b = int(a_s), int(b_s)
        else:
            a = b = int(base)
        if step <= 0:
            continue
        v = a
        while v <= b:
            vals.add(v)
            v += step
    return vals


def next_cron_occurrences(cron_expr: str, start_utc_iso: str, tz_rule: dict,
                          count: int, spring_policy: str = "skip") -> list[str]:
    if count <= 0:
        return []

    parts = cron_expr.split()
    if len(parts) != 5:
        return []
    f_min, f_hour, f_dom, f_mon, f_dow = parts

    minutes = _parse_field(f_min, 0, 59)
    hours = _parse_field(f_hour, 0, 23)
    doms = _parse_field(f_dom, 1, 31)
    months = _parse_field(f_mon, 1, 12)
    dows_raw = _parse_field(f_dow, 0, 7)
    dows = {(d % 7) for d in dows_raw}

    dom_star = (f_dom.strip() == "*")
    dow_star = (f_dow.strip() == "*")
    or_mode = (not dom_star) and (not dow_star)

    base_off = int(tz_rule.get("base_offset_min", 0))
    dst_off = int(tz_rule.get("dst_offset_min", 0))
    spring_s = tz_rule.get("spring_utc")
    fall_s = tz_rule.get("fall_utc")

    has_dst = (spring_s is not None and fall_s is not None
               and spring_s != fall_s and dst_off != base_off)
    spring_dt = _parse_iso(spring_s) if has_dst else None
    fall_dt = _parse_iso(fall_s) if has_dst else None

    def is_dst(t: datetime.datetime) -> bool:
        return spring_dt <= t < fall_dt

    start_dt = _parse_iso(start_utc_iso)

    min_list = sorted(minutes)
    hour_list = sorted(hours)

    results: list[str] = []
    last_utc = None

    local_start = start_dt + datetime.timedelta(minutes=base_off)
    d = local_start.date() - datetime.timedelta(days=2)
    end_date = local_start.date() + datetime.timedelta(days=40 * 366)

    one_day = datetime.timedelta(days=1)

    while d <= end_date:
        if d.month in months:
            dom_ok = d.day in doms
            dow_ok = ((d.weekday() + 1) % 7) in dows
            hit = (dom_ok or dow_ok) if or_mode else (dom_ok and dow_ok)
            if hit:
                for hh in hour_list:
                    for mm in min_list:
                        local = datetime.datetime(d.year, d.month, d.day, hh, mm, 0)
                        if not has_dst:
                            utc = local - datetime.timedelta(minutes=base_off)
                        else:
                            t_dst = local - datetime.timedelta(minutes=dst_off)
                            t_base = local - datetime.timedelta(minutes=base_off)
                            v_dst = is_dst(t_dst)
                            v_base = not is_dst(t_base)
                            if v_dst:
                                utc = t_dst
                            elif v_base:
                                utc = t_base
                            else:
                                if spring_policy == "shift_forward":
                                    utc = spring_dt
                                else:
                                    continue
                        if last_utc is not None and utc == last_utc:
                            continue
                        last_utc = utc
                        if utc > start_dt:
                            results.append(_fmt(utc))
                            if len(results) >= count:
                                return results
        d += one_day

    return results
```

## ENG_07　三路CSV主键对齐合并引擎（工程实践 · 极难（Extreme））

```python
import csv
import io


def _read_csv(text: str):
    rows = list(csv.reader(io.StringIO(text)))
    if not rows:
        return [], []
    return rows[0], rows[1:]


def diff_and_patch_csv_streams(base_csv: str, left_csv: str, right_csv: str,
                               key_cols: list[str], conflict_policy: str = "fail") -> dict:
    b_head, b_rows = _read_csv(base_csv)
    l_head, l_rows = _read_csv(left_csv)
    r_head, r_rows = _read_csv(right_csv)

    b_idx = {c: i for i, c in enumerate(b_head)}
    l_idx = {c: i for i, c in enumerate(l_head)}
    r_idx = {c: i for i, c in enumerate(r_head)}

    cols = b_head

    def to_map(rows, idx):
        out = {}
        for row in rows:
            pk = tuple(row[idx[c]] for c in key_cols)
            out[pk] = {c: row[idx[c]] for c in cols}
        return out

    base = to_map(b_rows, b_idx)
    left = to_map(l_rows, l_idx)
    right = to_map(r_rows, r_idx)

    all_keys = set(base) | set(left) | set(right)

    conflicts = []
    result_rows = {}
    inserted = 0
    deleted = 0
    updated = 0

    def winner():
        return "right" if conflict_policy == "right_wins" else "left"

    for pk in all_keys:
        in_b = pk in base
        in_l = pk in left
        in_r = pk in right
        b_row = base.get(pk)
        l_row = left.get(pk)
        r_row = right.get(pk)

        if in_b and in_l and in_r:
            if l_row == b_row and r_row == b_row:
                result_rows[pk] = dict(b_row)
                continue
            if l_row == r_row:
                result_rows[pk] = dict(l_row)
                updated += 1
                continue
            merged = {}
            bad = []
            for c in cols:
                if c in key_cols:
                    merged[c] = b_row[c]
                    continue
                bv, lv, rv = b_row[c], l_row[c], r_row[c]
                if lv == bv and rv == bv:
                    merged[c] = bv
                elif lv == bv:
                    merged[c] = rv
                elif rv == bv:
                    merged[c] = lv
                elif lv == rv:
                    merged[c] = lv
                else:
                    bad.append(c)
                    merged[c] = rv if winner() == "right" else lv
            if bad:
                conflicts.append({"key": pk, "cols": sorted(bad)})
            result_rows[pk] = merged
            if merged != b_row:
                updated += 1

        elif in_b and (not in_l) and (not in_r):
            deleted += 1

        elif in_b and (in_l != in_r):
            other = l_row if in_l else r_row
            other_side = "left" if in_l else "right"
            if other == b_row:
                deleted += 1
            else:
                conflicts.append({"key": pk, "cols": ["__ROW_DELETE__"]})
                if conflict_policy != "fail":
                    if other_side == winner():
                        result_rows[pk] = dict(other)
                        updated += 1
                    else:
                        deleted += 1

        else:
            if in_l and in_r:
                if l_row == r_row:
                    result_rows[pk] = dict(l_row)
                    inserted += 1
                else:
                    bad = [c for c in cols if l_row[c] != r_row[c]]
                    conflicts.append({"key": pk, "cols": sorted(bad)})
                    chosen = r_row if winner() == "right" else l_row
                    result_rows[pk] = dict(chosen)
                    inserted += 1
            elif in_l or in_r:
                result_rows[pk] = dict(l_row if in_l else r_row)
                inserted += 1

    order = sorted(result_rows.keys(), key=lambda k: str(k))
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(b_head)
    for pk in order:
        w.writerow([result_rows[pk][c] for c in b_head])
    merged_csv = buf.getvalue()

    conflict_count = len(conflicts)
    if conflict_policy == "fail" and conflict_count > 0:
        status = "CONFLICT"
        merged_csv = None
    else:
        status = "OK"

    return {
        "status": status,
        "merged_csv": merged_csv,
        "conflicts": conflicts,
        "stats": {
            "inserted": inserted,
            "deleted": deleted,
            "updated": updated,
            "conflict_count": conflict_count,
        },
    }
```

## ENG_08　沙箱配置模板依赖图解析求值（工程实践 · 极难（Extreme））

```python
import copy


class _Missing(Exception):
    pass


class _Fail(Exception):
    def __init__(self, msg):
        super().__init__(msg)
        self.msg = msg


class _Cycle(Exception):
    def __init__(self, msg):
        super().__init__(msg)
        self.msg = msg


def _scan(s: str):
    segs = []
    buf = []
    i = 0
    n = len(s)
    while i < n:
        if s[i] == "\\" and i + 2 < n and s[i + 1] == "{" and s[i + 2] == "{":
            buf.append("{{")
            i += 3
            continue
        if s[i] == "{" and i + 1 < n and s[i + 1] == "{":
            j = s.find("}}", i + 2)
            if j == -1:
                raise _Fail("未闭合的 {{ ：" + s)
            if buf:
                segs.append(("lit", "".join(buf)))
                buf = []
            segs.append(("expr", s[i + 2:j]))
            i = j + 2
            continue
        buf.append(s[i])
        i += 1
    if buf:
        segs.append(("lit", "".join(buf)))
    return segs


def _split_filters(expr: str):
    parts = []
    buf = []
    q = None
    for c in expr:
        if q:
            if c == q:
                q = None
            buf.append(c)
        elif c in ('"', "'"):
            q = c
            buf.append(c)
        elif c == "|":
            parts.append("".join(buf))
            buf = []
        else:
            buf.append(c)
    parts.append("".join(buf))
    return parts


def _parse_filter(f: str):
    if "(" in f:
        name = f[:f.index("(")].strip()
        rest = f[f.index("(") + 1:]
        if not rest.rstrip().endswith(")"):
            raise _Fail("过滤器参数括号未闭合：" + f)
        arg = rest.rstrip()[:-1].strip()
        if len(arg) >= 2 and arg[0] == arg[-1] and arg[0] in ('"', "'"):
            arg = arg[1:-1]
        return name, arg
    return f.strip(), None


def resolve_template_graph(variables: dict[str, object], max_depth: int = 32) -> dict:
    raw = copy.deepcopy(variables)
    errors: list[str] = []
    memo = {}
    stack = []

    def nav(node, segs):
        cur = node
        for seg in segs:
            if isinstance(cur, dict):
                if seg in cur:
                    cur = cur[seg]
                else:
                    raise _Missing()
            elif isinstance(cur, list):
                if seg.isdigit():
                    idx = int(seg)
                    if 0 <= idx < len(cur):
                        cur = cur[idx]
                    else:
                        raise _Missing()
                else:
                    raise _Missing()
            else:
                raise _Missing()
        return cur

    def resolve_path(segs, depth):
        key = tuple(segs)
        if key in memo:
            return memo[key]
        if key in stack:
            chain = [".".join(p) if p else "<root>" for p in stack]
            chain.append(".".join(key) if key else "<root>")
            raise _Cycle("检测到循环依赖：" + " -> ".join(chain))
        if depth > max_depth:
            raise _Fail("超出最大递归深度 %d" % max_depth)
        node = nav(raw, segs)
        stack.append(key)
        try:
            val = resolve_node(node, list(segs), depth)
        finally:
            stack.pop()
        memo[key] = val
        return val

    def resolve_node(node, path, depth):
        if isinstance(node, dict):
            return {k: resolve_node(v, path + [k], depth) for k, v in node.items()}
        if isinstance(node, list):
            return [resolve_node(v, path + [str(i)], depth) for i, v in enumerate(node)]
        if isinstance(node, str):
            return resolve_string(node, depth)
        return node

    def apply_filter(name, arg, val, st):
        if name == "upper":
            return str(val).upper()
        if name == "lower":
            return str(val).lower()
        if name == "trim":
            return str(val).strip()
        if name == "int":
            try:
                return int(val)
            except (TypeError, ValueError):
                raise _Fail("int 过滤器无法转换：%r" % (val,))
        if name == "quote":
            return '"' + str(val).replace('"', '\\"') + '"'
        if name == "join":
            if not isinstance(val, list):
                raise _Fail("join 过滤器要求列表，实际为 %s" % type(val).__name__)
            sep = "" if arg is None else arg
            return sep.join(str(x) for x in val)
        if name == "default":
            if st["missing"] or val is None or val == "":
                return "" if arg is None else arg
            return val
        raise _Fail("未知过滤器：" + name)

    def eval_expr(expr, depth):
        parts = _split_filters(expr)
        path_str = parts[0].strip()
        flts = [p.strip() for p in parts[1:] if p.strip()]
        segs = [x for x in path_str.split(".")] if path_str else []

        parsed = []
        has_default = False
        for f in flts:
            name, arg = _parse_filter(f)
            if name == "default":
                has_default = True
            parsed.append((name, arg))

        st = {"missing": False}
        try:
            val = resolve_path(segs, depth + 1)
        except _Missing:
            if not has_default:
                raise _Fail("未知变量路径：" + path_str)
            val = None
            st["missing"] = True

        for name, arg in parsed:
            val = apply_filter(name, arg, val, st)
        return val

    def resolve_string(s, depth):
        try:
            segs = _scan(s)
        except _Fail as e:
            errors.append(e.msg)
            return s
        if not segs:
            return s
        if len(segs) == 1 and segs[0][0] == "expr":
            try:
                return copy.deepcopy(eval_expr(segs[0][1], depth))
            except (_Fail, _Cycle, _Missing) as e:
                errors.append(getattr(e, "msg", str(e)))
                return s
        out = []
        for kind, text in segs:
            if kind == "lit":
                out.append(text)
            else:
                try:
                    v = eval_expr(text, depth)
                    out.append("" if v is None else str(v))
                except (_Fail, _Cycle, _Missing) as e:
                    errors.append(getattr(e, "msg", str(e)))
        return "".join(out)

    try:
        resolved = resolve_path([], 0)
    except (_Fail, _Cycle, _Missing) as e:
        errors.append(getattr(e, "msg", str(e)))
        resolved = copy.deepcopy(raw)

    if not isinstance(resolved, dict):
        resolved = {}

    return {"ok": len(errors) == 0, "resolved": resolved, "errors": errors}
```

## ENG_09　布尔查询与BM25检索引擎（工程实践 · 极难（Extreme））

```python
import math
import re

_TOKEN = re.compile(r"[A-Za-z0-9_]+")


def build_inverted_query_engine(docs: list[dict], queries: list[str],
                                field_weights: dict[str, float] | None = None,
                                top_k: int = 5) -> list[list[dict]]:
    fw = field_weights or {}
    w_title = fw.get("title", 1.0)
    w_body = fw.get("body", 1.0)

    n = len(docs)
    ids = []
    title_toks = []
    body_toks = []
    title_sets = []
    body_sets = []
    for d in docs:
        ids.append(d["id"])
        tt = [t.lower() for t in _TOKEN.findall(str(d.get("title", "")))]
        bt = [t.lower() for t in _TOKEN.findall(str(d.get("body", "")))]
        title_toks.append(tt)
        body_toks.append(bt)
        title_sets.append(set(tt))
        body_sets.append(set(bt))

    df = {}
    for i in range(n):
        for t in title_sets[i] | body_sets[i]:
            df[t] = df.get(t, 0) + 1

    avgdl_title = (sum(len(t) for t in title_toks) / n) if n else 0.0
    avgdl_body = (sum(len(t) for t in body_toks) / n) if n else 0.0

    k1 = 1.5
    b = 0.75

    def idf(t):
        d = df.get(t, 0)
        return math.log((n - d + 0.5) / (d + 0.5) + 1.0)

    def lex(q):
        toks = []
        i = 0
        ln = len(q)
        while i < ln:
            c = q[i]
            if c.isspace():
                i += 1
                continue
            if c == '"':
                j = q.find('"', i + 1)
                if j == -1:
                    toks.append(("phrase", q[i + 1:]))
                    i = ln
                else:
                    toks.append(("phrase", q[i + 1:j]))
                    i = j + 1
                continue
            if c == "(":
                toks.append(("lp", "("))
                i += 1
                continue
            if c == ")":
                toks.append(("rp", ")"))
                i += 1
                continue
            j = i
            while j < ln and (not q[j].isspace()) and q[j] not in '()"':
                j += 1
            word = q[i:j]
            if word == "AND":
                toks.append(("and", word))
            elif word == "OR":
                toks.append(("or", word))
            elif word == "NOT":
                toks.append(("not", word))
            else:
                toks.append(("term", word))
            i = j
        return toks

    def phrase_tokens(text):
        return [t.lower() for t in _TOKEN.findall(text)]

    def term_match(t):
        res = set()
        for i in range(n):
            if t in title_sets[i] or t in body_sets[i]:
                res.add(i)
        return res

    def phrase_match(toks):
        res = set()
        L = len(toks)
        if L == 0:
            return res
        for i in range(n):
            for seq in (title_toks[i], body_toks[i]):
                m = len(seq)
                if m < L:
                    continue
                for s in range(m - L + 1):
                    if seq[s:s + L] == toks:
                        res.add(i)
                        break
                if i in res:
                    break
        return res

    class _Parser:
        def __init__(self, toks):
            self.toks = toks
            self.p = 0

        def peek(self):
            return self.toks[self.p] if self.p < len(self.toks) else None

        def parse(self):
            node = self.parse_or()
            return node

        def parse_or(self):
            node = self.parse_and()
            while True:
                t = self.peek()
                if t and t[0] == "or":
                    self.p += 1
                    rhs = self.parse_and()
                    node = ("or", node, rhs)
                else:
                    break
            return node

        def parse_and(self):
            node = self.parse_unary()
            while True:
                t = self.peek()
                if t and t[0] == "and":
                    self.p += 1
                    rhs = self.parse_unary()
                    node = ("and", node, rhs)
                elif t and t[0] in ("term", "phrase", "lp", "not"):
                    rhs = self.parse_unary()
                    node = ("and", node, rhs)
                else:
                    break
            return node

        def parse_unary(self):
            t = self.peek()
            if t and t[0] == "not":
                self.p += 1
                return ("not", self.parse_unary())
            return self.parse_primary()

        def parse_primary(self):
            t = self.peek()
            if t is None:
                return ("empty",)
            if t[0] == "lp":
                self.p += 1
                node = self.parse_or()
                t2 = self.peek()
                if t2 and t2[0] == "rp":
                    self.p += 1
                return node
            if t[0] == "phrase":
                self.p += 1
                return ("phrase", phrase_tokens(t[1]))
            if t[0] == "term":
                self.p += 1
                return ("term", t[1].lower())
            self.p += 1
            return ("empty",)

    all_docs = set(range(n))

    def ev(node):
        kind = node[0]
        if kind == "term":
            return term_match(node[1])
        if kind == "phrase":
            return phrase_match(node[1])
        if kind == "not":
            return all_docs - ev(node[1])
        if kind == "and":
            return ev(node[1]) & ev(node[2])
        if kind == "or":
            return ev(node[1]) | ev(node[2])
        return set()

    def collect_pos(node, out):
        kind = node[0]
        if kind == "term":
            out.add(node[1])
        elif kind == "phrase":
            for t in node[1]:
                out.add(t)
        elif kind == "and":
            collect_pos(node[1], out)
            collect_pos(node[2], out)
        elif kind == "or":
            collect_pos(node[1], out)
            collect_pos(node[2], out)

    def score_doc(i, pos_terms):
        total = 0.0
        dl_t = len(title_toks[i])
        dl_b = len(body_toks[i])
        for t in pos_terms:
            idv = idf(t)
            tf_t = title_toks[i].count(t)
            if tf_t > 0 and avgdl_title > 0:
                bm_t = idv * (tf_t * (k1 + 1.0)) / (tf_t + k1 * (1.0 - b + b * dl_t / avgdl_title))
            else:
                bm_t = 0.0
            tf_b = body_toks[i].count(t)
            if tf_b > 0 and avgdl_body > 0:
                bm_b = idv * (tf_b * (k1 + 1.0)) / (tf_b + k1 * (1.0 - b + b * dl_b / avgdl_body))
            else:
                bm_b = 0.0
            total += w_title * bm_t + w_body * bm_b
        return round(total, 6)

    results = []
    for q in queries:
        if top_k <= 0 or not str(q).strip():
            results.append([])
            continue
        toks = lex(str(q))
        if not toks:
            results.append([])
            continue
        parser = _Parser(toks)
        tree = parser.parse()
        cand = ev(tree)
        if not cand:
            results.append([])
            continue
        pos = set()
        collect_pos(tree, pos)
        scored = []
        for i in cand:
            scored.append((score_doc(i, pos), ids[i]))
        scored.sort(key=lambda x: (-x[0], x[1]))
        results.append([{"id": did, "score": sc} for sc, did in scored[:top_k]])

    return results
```

## ENG_10　WAL日志校验和恢复与压缩重建（工程实践 · 极难（Extreme））

```python
import struct
import zlib

_HEADER = struct.Struct(">QBHI")
_FIXED = 2 + _HEADER.size + 4


def _pack_frame(lsn: int, op_type: int, key: str, val: str) -> bytes:
    kb = key.encode("utf-8")
    vb = val.encode("utf-8")
    body = _HEADER.pack(lsn, op_type, len(kb), len(vb)) + kb + vb
    crc = zlib.crc32(body) & 0xFFFFFFFF
    return b"WL" + body + struct.pack(">I", crc)


def compact_wal_segments(segments: list[bytes], base_snapshot: dict[str, str] | None = None) -> dict:
    state = dict(base_snapshot) if base_snapshot else {}
    max_valid_lsn = 0
    valid_records = 0
    truncated_segments: list[int] = []
    dropped_bytes = 0

    for si, seg in enumerate(segments):
        seg = bytes(seg)
        n = len(seg)
        off = 0
        broken = False

        while off < n:
            if off + _FIXED > n:
                broken = True
                break
            if seg[off:off + 2] != b"WL":
                broken = True
                break

            lsn, op_type, key_len, val_len = _HEADER.unpack(seg[off + 2:off + 2 + _HEADER.size])

            if lsn == 0 or op_type not in (1, 2) or key_len == 0:
                broken = True
                break
            if op_type == 2 and val_len != 0:
                broken = True
                break

            body_start = off + 2
            body_end = body_start + _HEADER.size + key_len + val_len
            if body_end + 4 > n:
                broken = True
                break

            body = seg[body_start:body_end]
            crc = struct.unpack(">I", seg[body_end:body_end + 4])[0]
            if crc != (zlib.crc32(body) & 0xFFFFFFFF):
                broken = True
                break

            kb = seg[body_start + _HEADER.size: body_start + _HEADER.size + key_len]
            vb = seg[body_start + _HEADER.size + key_len: body_end]
            try:
                key = kb.decode("utf-8")
                val = vb.decode("utf-8")
            except UnicodeDecodeError:
                broken = True
                break

            if lsn > max_valid_lsn:
                max_valid_lsn = lsn
                valid_records += 1
                if op_type == 1:
                    state[key] = val
                else:
                    state.pop(key, None)

            off = body_end + 4

        if broken:
            truncated_segments.append(si)
            dropped_bytes += n - off

    out = bytearray()
    new_lsn = 1
    for key in sorted(state.keys(), key=lambda k: k.encode("utf-8")):
        out += _pack_frame(new_lsn, 1, key, state[key])
        new_lsn += 1

    return {
        "state": state,
        "max_valid_lsn": max_valid_lsn,
        "valid_records": valid_records,
        "truncated_segments": truncated_segments,
        "dropped_bytes": dropped_bytes,
        "compacted_wal": bytes(out),
    }
```

## ADV_01　异步单飞去重与并发上限（对抗专题 · 困难（Hard））

```python
import asyncio
from typing import Awaitable, Callable


async def run_singleflight_batch(
    requests: list[str],
    loader: Callable[[str], Awaitable[object]],
    max_inflight: int = 8,
) -> list[dict]:
    if max_inflight <= 0:
        raise ValueError("max_inflight 必须为正整数")
    if not requests:
        return []

    sem = asyncio.Semaphore(max_inflight)

    order: list[str] = []
    index_of: dict[str, int] = {}
    for k in requests:
        if k not in index_of:
            index_of[k] = len(order)
            order.append(k)

    results: list = [None] * len(order)

    async def run(key: str, idx: int) -> None:
        async with sem:
            try:
                value = await loader(key)
            except Exception as exc:
                results[idx] = {"key": key, "ok": False, "error": type(exc).__name__}
            else:
                results[idx] = {"key": key, "ok": True, "value": value}

    tasks = [asyncio.ensure_future(run(k, i)) for i, k in enumerate(order)]
    await asyncio.gather(*tasks)

    return [results[index_of[k]] for k in requests]
```

## ADV_02　并发转账原子账本（对抗专题 · 困难（Hard））

```python
import threading


def run_parallel_transfers(accounts: dict[str, int], transfers: list[dict], workers: int = 4) -> dict:
    if workers < 1:
        raise ValueError("workers 必须 >= 1")

    balances = dict(accounts)
    n = len(transfers)

    lock = threading.Lock()
    cursor = [0]
    succeeded: list[int] = []
    rejected: list[dict] = []

    def process(t: dict) -> None:
        tid = t.get("id")
        src = t.get("from")
        dst = t.get("to")
        amt = t.get("amount")

        if src not in balances or dst not in balances:
            rejected.append({"id": tid, "reason": "UNKNOWN_ACCOUNT"})
            return
        if isinstance(amt, bool) or not isinstance(amt, int) or amt <= 0:
            rejected.append({"id": tid, "reason": "INVALID_AMOUNT"})
            return
        if src == dst:
            rejected.append({"id": tid, "reason": "SELF_TRANSFER"})
            return
        if balances[src] < amt:
            rejected.append({"id": tid, "reason": "INSUFFICIENT_FUNDS"})
            return

        balances[src] -= amt
        balances[dst] += amt
        succeeded.append(tid)

    def worker() -> None:
        while True:
            with lock:
                i = cursor[0]
                if i >= n:
                    return
                cursor[0] = i + 1
                process(transfers[i])

    if n > 0:
        k = workers if workers < n else n
        threads = [threading.Thread(target=worker) for _ in range(k)]
        for th in threads:
            th.start()
        for th in threads:
            th.join()

    succeeded.sort()
    rejected.sort(key=lambda x: x["id"])

    return {"balances": balances, "succeeded": succeeded, "rejected": rejected}
```

## ADV_03　异步公平读写锁（对抗专题 · 极难（Extreme））

```python
import asyncio


class FairRWLock:
    def __init__(self):
        self._readers = 0
        self._writer = False
        self._queue = []

    def _remove(self, entry):
        for i, e in enumerate(self._queue):
            if e is entry:
                del self._queue[i]
                return

    def _wake(self):
        while self._queue:
            head = self._queue[0]
            if head[0] == "w":
                if self._readers > 0 or self._writer:
                    return
                self._queue.pop(0)
                self._writer = True
                head[2] = True
                if not head[1].done():
                    head[1].set_result(None)
                return
            if self._writer:
                return
            self._queue.pop(0)
            self._readers += 1
            head[2] = True
            if not head[1].done():
                head[1].set_result(None)

    async def acquire_read(self) -> None:
        if not self._writer and not self._queue:
            self._readers += 1
            return
        loop = asyncio.get_running_loop()
        fut = loop.create_future()
        entry = ["r", fut, False]
        self._queue.append(entry)
        try:
            await fut
        except asyncio.CancelledError:
            if entry[2]:
                self._readers -= 1
            else:
                self._remove(entry)
            self._wake()
            raise

    async def acquire_write(self) -> None:
        if not self._writer and self._readers == 0 and not self._queue:
            self._writer = True
            return
        loop = asyncio.get_running_loop()
        fut = loop.create_future()
        entry = ["w", fut, False]
        self._queue.append(entry)
        try:
            await fut
        except asyncio.CancelledError:
            if entry[2]:
                self._writer = False
            else:
                self._remove(entry)
            self._wake()
            raise

    def release_read(self) -> None:
        if self._readers <= 0:
            raise RuntimeError("未持有读锁，无法释放")
        self._readers -= 1
        self._wake()

    def release_write(self) -> None:
        if not self._writer:
            raise RuntimeError("未持有写锁，无法释放")
        self._writer = False
        self._wake()


def create_fair_rwlock() -> "FairRWLock":
    return FairRWLock()
```

## ADV_04　位流遥测帧解码器（对抗专题 · 困难（Hard））

```python
def _crc8(data: bytes) -> int:
    crc = 0
    for b in data:
        crc ^= b
        for _ in range(8):
            if crc & 0x80:
                crc = ((crc << 1) ^ 0x07) & 0xFF
            else:
                crc = (crc << 1) & 0xFF
    return crc


def decode_telemetry_frames(data: bytes) -> list[dict]:
    out = []
    i = 0
    n = len(data)

    while i < n:
        if i + 2 > n:
            raise ValueError("帧头部字节不足")
        h = (data[i] << 8) | data[i + 1]

        sig = (h >> 12) & 0xF
        if sig != 0xA:
            raise ValueError("帧签名非法")
        channel = (h >> 9) & 0x7
        count = (h >> 4) & 0x1F
        flags = h & 0xF
        if flags & 0b1100:
            raise ValueError("保留标志位必须为 0")

        if channel <= 2:
            width = 8
        elif channel <= 5:
            width = 12
        else:
            width = 16

        nbytes = (count * width + 7) // 8
        if i + 2 + nbytes + 1 > n:
            raise ValueError("帧数据字节不足")

        payload = data[i:i + 2 + nbytes]
        crc = data[i + 2 + nbytes]
        if _crc8(payload) != crc:
            raise ValueError("CRC-8 校验失败")

        bits = int.from_bytes(data[i + 2:i + 2 + nbytes], "big")
        total_bits = nbytes * 8
        used_bits = count * width

        vals = []
        mask = (1 << width) - 1
        for k in range(count):
            shift = total_bits - (k + 1) * width
            vals.append((bits >> shift) & mask)

        if total_bits > used_bits:
            pad = bits & ((1 << (total_bits - used_bits)) - 1)
            if pad != 0:
                raise ValueError("补位必须全为 0")

        if flags & 0x2:
            sign_bit = 1 << (width - 1)
            full = 1 << width
            vals = [v - full if (v & sign_bit) else v for v in vals]

        if flags & 0x1:
            acc = []
            s = 0
            for idx, v in enumerate(vals):
                s = v if idx == 0 else s + v
                acc.append(s)
            vals = acc

        out.append({"channel": channel, "values": vals})
        i += 2 + nbytes + 1

    return out
```

## ADV_05　IPv4分片重组与校验（对抗专题 · 极难（Extreme））

```python
def _checksum_ok(header: bytes) -> bool:
    s = 0
    for i in range(0, len(header) - 1, 2):
        s += (header[i] << 8) | header[i + 1]
    while s >> 16:
        s = (s & 0xFFFF) + (s >> 16)
    return s == 0xFFFF


def _ip(b: bytes) -> str:
    return "%d.%d.%d.%d" % (b[0], b[1], b[2], b[3])


def reassemble_ipv4_packets(packets: list[bytes]) -> list[dict]:
    groups: dict = {}
    standalone = []

    for pkt in packets:
        if len(pkt) < 20:
            continue
        ver = pkt[0] >> 4
        ihl = pkt[0] & 0x0F
        if ver != 4 or ihl < 5 or ihl > 15:
            continue
        hlen = ihl * 4
        if hlen > len(pkt):
            continue

        total_length = (pkt[2] << 8) | pkt[3]
        if total_length < hlen or total_length > len(pkt):
            continue

        flags_field = (pkt[6] << 8) | pkt[7]
        if flags_field & 0x8000:
            continue
        mf = 1 if (flags_field & 0x2000) else 0
        offset = (flags_field & 0x1FFF) * 8

        if not _checksum_ok(pkt[:hlen]):
            continue

        payload = pkt[hlen:total_length]

        src = _ip(pkt[12:16])
        dst = _ip(pkt[16:20])
        proto = pkt[9]
        ident = (pkt[4] << 8) | pkt[5]

        if mf == 0 and offset == 0:
            standalone.append((src, dst, proto, ident, payload))
            continue

        if len(payload) == 0:
            continue
        if mf == 1 and (len(payload) % 8) != 0:
            continue
        if offset + len(payload) > 65535:
            continue

        groups.setdefault((src, dst, proto, ident), []).append((offset, mf, payload))

    datagrams = []
    for key, frags in groups.items():
        tails = [f for f in frags if f[1] == 0]
        if len(tails) != 1:
            continue
        tail_end = tails[0][0] + len(tails[0][2])

        frags_sorted = sorted(frags, key=lambda f: f[0])
        cur = 0
        ok = True
        for off, _mf, pl in frags_sorted:
            if off != cur:
                ok = False
                break
            if off + len(pl) > tail_end:
                ok = False
                break
            cur = off + len(pl)
        if not ok or cur != tail_end:
            continue

        data = b"".join(f[2] for f in frags_sorted)
        datagrams.append((key[0], key[1], key[2], key[3], data))

    for (src, dst, proto, ident, data) in standalone:
        datagrams.append((src, dst, proto, ident, data))

    datagrams.sort(key=lambda d: (d[0], d[1], d[2], d[3]))

    return [{"src": d[0], "dst": d[1], "proto": d[2], "id": d[3], "payload": d[4]}
            for d in datagrams]
```

## ADV_06　bfloat16批量舍入转码（对抗专题 · 极难（Extreme））

```python
def encode_bfloat16_stream(raw: bytes, mode: str = "rne") -> bytes:
    if mode not in ("rne", "rtz"):
        raise ValueError("mode 仅支持 'rne' 或 'rtz'")
    if len(raw) % 4 != 0:
        raise ValueError("raw 长度必须是 4 的倍数")
    if not raw:
        return b""

    out = bytearray()
    for i in range(0, len(raw), 4):
        u = int.from_bytes(raw[i:i + 4], "big")
        exp = (u >> 23) & 0xFF
        mant = u & 0x7FFFFF
        sign = u >> 31

        if exp == 0xFF:
            if mant != 0:
                out += b"\x7f\xc0"
            else:
                out += b"\xff\x80" if sign else b"\x7f\x80"
            continue

        if exp == 0 and mant == 0:
            out += b"\x80\x00" if sign else b"\x00\x00"
            continue

        hi = u >> 16
        if mode == "rne":
            lo = u & 0xFFFF
            if lo > 0x8000 or (lo == 0x8000 and (hi & 1)):
                hi += 1
            if (hi & 0x7FFF) > 0x7F7F:
                hi = 0xFF80 if sign else 0x7F80

        out.append((hi >> 8) & 0xFF)
        out.append(hi & 0xFF)

    return bytes(out)
```

## ADV_07　归档清单路径穿越校验（对抗专题 · 困难（Hard））

```python
import re

_DRIVE = re.compile(r"^[A-Za-z]:")


class _Reject(Exception):
    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason


def validate_archive_manifest(entries: list[dict]) -> dict:
    for e in entries:
        if e.get("kind") not in ("file", "dir", "symlink", "hardlink"):
            raise ValueError("非法 kind: %r" % (e.get("kind"),))

    nodes: dict = {}
    accepted: list[str] = []
    rejected: list[dict] = []

    def norm_components(p):
        if not isinstance(p, str) or p == "" or "\x00" in p or "\\" in p \
                or p.startswith("/") or _DRIVE.match(p):
            raise _Reject("INVALID_PATH")
        comps = p.split("/")
        if any(c == ".." for c in comps):
            raise _Reject("PATH_TRAVERSAL")
        out = [c for c in comps if c not in ("", ".")]
        if not out:
            raise _Reject("INVALID_PATH")
        return out

    def resolve_parent(parent_comps, created):
        cur = []
        hops = 0
        pending = list(parent_comps)
        while pending:
            c = pending.pop(0)
            if c in ("", "."):
                continue
            if c == "..":
                raise _Reject("PATH_TRAVERSAL")
            cand = tuple(cur + [c])
            node = nodes.get(cand)
            if node is None:
                nodes[cand] = {"type": "dir", "implicit": True, "target": None}
                created.append(cand)
                cur.append(c)
                continue
            t = node["type"]
            if t == "dir":
                cur.append(c)
            elif t == "file":
                raise _Reject("NOT_A_DIRECTORY")
            else:
                hops += 1
                if hops > 40:
                    raise _Reject("SYMLINK_LOOP")
                pending = list(node["target"]) + pending
                cur = []
        return cur

    def resolve_full(comps):
        cur = []
        hops = 0
        pending = list(comps)
        while pending:
            c = pending.pop(0)
            if c in ("", "."):
                continue
            if c == "..":
                if not cur:
                    return None
                cur.pop()
                continue
            cand = tuple(cur + [c])
            node = nodes.get(cand)
            if node is None:
                return None
            t = node["type"]
            if t == "symlink":
                hops += 1
                if hops > 40:
                    return None
                pending = list(node["target"]) + pending
                cur = []
                continue
            if t == "file" and pending:
                return None
            cur.append(c)
        node = nodes.get(tuple(cur))
        if node is None:
            return None
        return node["type"]

    for idx, e in enumerate(entries):
        kind = e.get("kind")
        created = []
        try:
            comps = norm_components(e.get("path"))
            parent = resolve_parent(comps[:-1], created)
            last = comps[-1]
            full = tuple(parent + [last])

            existing = nodes.get(full)
            if existing is not None:
                if kind == "dir" and existing["type"] == "dir" and existing.get("implicit"):
                    existing["implicit"] = False
                    accepted.append("/".join(full))
                    continue
                raise _Reject("DUPLICATE")

            if kind == "dir":
                nodes[full] = {"type": "dir", "implicit": False, "target": None}

            elif kind == "file":
                nodes[full] = {"type": "file", "implicit": False, "target": None}

            elif kind == "symlink":
                tgt = e.get("target")
                if not isinstance(tgt, str) or tgt == "" or "\x00" in tgt or "\\" in tgt \
                        or tgt.startswith("/") or _DRIVE.match(tgt):
                    raise _Reject("SYMLINK_ESCAPE")
                base = list(parent)
                for c in tgt.split("/"):
                    if c in ("", "."):
                        continue
                    if c == "..":
                        if not base:
                            raise _Reject("SYMLINK_ESCAPE")
                        base.pop()
                    else:
                        base.append(c)
                nodes[full] = {"type": "symlink", "implicit": False, "target": tuple(base)}

            else:
                tgt = e.get("target")
                try:
                    tcomps = norm_components(tgt)
                except _Reject:
                    raise _Reject("DANGLING_HARDLINK")
                if resolve_full(tcomps) != "file":
                    raise _Reject("DANGLING_HARDLINK")
                nodes[full] = {"type": "file", "implicit": False, "target": None}

            accepted.append("/".join(full))

        except _Reject as r:
            for c in reversed(created):
                nodes.pop(c, None)
            rejected.append({"index": idx, "reason": r.reason})

    return {"accepted": accepted, "rejected": rejected}
```

## ADV_08　抗回溯灾难扩展通配匹配器（对抗专题 · 极难（Extreme））

```python
class _NFA:
    def __init__(self):
        self.eps = []
        self.trans = []

    def new_state(self):
        self.eps.append([])
        self.trans.append(None)
        return len(self.eps) - 1


def _build(nfa, items):
    start = nfa.new_state()
    cur = start
    for it in items:
        s, e = _build_item(nfa, it)
        nfa.eps[cur].append(s)
        cur = e
    return start, cur


def _build_item(nfa, it):
    kind = it[0]
    if kind == "lit":
        s = nfa.new_state()
        e = nfa.new_state()
        nfa.trans[s] = ("lit", it[1], e)
        return s, e
    if kind == "any":
        s = nfa.new_state()
        e = nfa.new_state()
        nfa.trans[s] = ("any", None, e)
        return s, e
    if kind == "class":
        s = nfa.new_state()
        e = nfa.new_state()
        nfa.trans[s] = ("class", (it[1], it[2]), e)
        return s, e
    if kind == "star":
        s = nfa.new_state()
        m = nfa.new_state()
        e = nfa.new_state()
        nfa.eps[s].append(e)
        nfa.eps[s].append(m)
        nfa.trans[m] = ("any", None, m)
        nfa.eps[m].append(e)
        return s, e
    if kind == "group":
        s = nfa.new_state()
        e = nfa.new_state()
        for alt in it[1]:
            a_s, a_e = _build(nfa, alt)
            nfa.eps[s].append(a_s)
            nfa.eps[a_e].append(e)
        return s, e
    raise ValueError("内部解析错误")


class _Parser:
    def __init__(self, pattern):
        self.p = pattern
        self.n = len(pattern)
        self.i = 0

    def parse(self):
        items = self.parse_seq(False)
        if self.i < self.n:
            raise ValueError("模式解析异常")
        return items

    def parse_seq(self, in_brace):
        items = []
        while self.i < self.n:
            c = self.p[self.i]
            if c == "\\":
                if self.i + 1 >= self.n:
                    raise ValueError("末尾孤立反斜杠")
                items.append(("lit", self.p[self.i + 1]))
                self.i += 2
                continue
            if c == "*":
                self.i += 1
                if not (items and items[-1][0] == "star"):
                    items.append(("star",))
                continue
            if c == "?":
                self.i += 1
                items.append(("any",))
                continue
            if c == "[":
                items.append(self.parse_class())
                continue
            if c == "{":
                self.i += 1
                items.append(("group", self.parse_alts()))
                continue
            if c == "}":
                if in_brace:
                    return items
                raise ValueError("括号外多余的 }")
            if c == ",":
                if in_brace:
                    return items
                items.append(("lit", ","))
                self.i += 1
                continue
            items.append(("lit", c))
            self.i += 1
        return items

    def parse_alts(self):
        alts = []
        while True:
            seq = self.parse_seq(True)
            alts.append(seq)
            if self.i < self.n and self.p[self.i] == ",":
                self.i += 1
                continue
            if self.i < self.n and self.p[self.i] == "}":
                self.i += 1
                break
            raise ValueError("未闭合的 {")
        if len(alts) == 1 and not alts[0]:
            raise ValueError("空花括号 {}")
        return alts

    def parse_class(self):
        self.i += 1
        negate = False
        if self.i < self.n and self.p[self.i] == "!":
            negate = True
            self.i += 1
        items = []
        first = True
        while True:
            if self.i >= self.n:
                raise ValueError("未闭合的 [")
            c = self.p[self.i]
            if c == "]":
                if first:
                    raise ValueError("字符类不允许未转义的 ] 作为首字符")
                self.i += 1
                break
            first = False
            if c == "\\":
                if self.i + 1 >= self.n:
                    raise ValueError("未闭合的 [")
                lo = self.p[self.i + 1]
                self.i += 2
            else:
                lo = c
                self.i += 1

            if self.i + 1 < self.n and self.p[self.i] == "-" and self.p[self.i + 1] != "]":
                self.i += 1
                c2 = self.p[self.i]
                if c2 == "\\":
                    if self.i + 1 >= self.n:
                        raise ValueError("未闭合的 [")
                    hi = self.p[self.i + 1]
                    self.i += 2
                else:
                    hi = c2
                    self.i += 1
                if ord(lo) > ord(hi):
                    raise ValueError("反向范围")
                items.append((ord(lo), ord(hi)))
            else:
                items.append((ord(lo), ord(lo)))

        if not items:
            raise ValueError("空字符类")
        return ("class", negate, items)


def safe_glob_match(pattern: str, text: str) -> bool:
    parser = _Parser(pattern)
    items = parser.parse()

    nfa = _NFA()
    start, end = _build(nfa, items)

    cache = {}

    def closure(s):
        m = cache.get(s)
        if m is not None:
            return m
        seen = {s}
        st = [s]
        while st:
            u = st.pop()
            for v in nfa.eps[u]:
                if v not in seen:
                    seen.add(v)
                    st.append(v)
        m = 0
        for u in seen:
            m |= 1 << u
        cache[s] = m
        return m

    cur = closure(start)

    for ch in text:
        nxt = 0
        m = cur
        while m:
            low = m & -m
            s = low.bit_length() - 1
            m ^= low
            tr = nfa.trans[s]
            if tr is None:
                continue
            kind, data, target = tr
            if kind == "lit":
                if ch == data:
                    nxt |= closure(target)
            elif kind == "any":
                nxt |= closure(target)
            else:
                negate, ranges = data
                o = ord(ch)
                hit = False
                for lo, hi in ranges:
                    if lo <= o <= hi:
                        hit = True
                        break
                if hit != negate:
                    nxt |= closure(target)
        if nxt == 0:
            return False
        cur = nxt

    return bool((cur >> end) & 1)
```

## ADV_09　弱引用观察者事件总线（对抗专题 · 极难（Extreme））

```python
import inspect
import weakref


class WeakEventBus:
    def __init__(self):
        self._subs = {}
        self._by_topic = {}
        self._counter = 0

    @staticmethod
    def _check_topic(topic):
        if not isinstance(topic, str) or topic == "":
            raise ValueError("topic 必须是非空字符串")

    def _drop(self, token):
        e = self._subs.pop(token, None)
        if e is None:
            return
        d = self._by_topic.get(e["topic"])
        if d is not None:
            if d.get(e["key"]) == token:
                del d[e["key"]]
            if not d:
                self._by_topic.pop(e["topic"], None)

    def _purge(self):
        dead = [tok for tok, e in self._subs.items()
                if e["ref"] is not None and e["ref"]() is None]
        for tok in dead:
            self._drop(tok)

    def subscribe(self, topic: str, callback, weak: bool = True) -> int:
        self._check_topic(topic)
        if not callable(callback):
            raise TypeError("callback 必须可调用")

        self._purge()

        is_method = inspect.ismethod(callback) and hasattr(callback, "__self__") \
            and hasattr(callback, "__func__")
        if is_method:
            key = ("m", id(callback.__self__), id(callback.__func__))
        else:
            key = ("o", id(callback))

        d = self._by_topic.setdefault(topic, {})
        if key in d:
            return d[key]

        self._counter += 1
        token = self._counter

        ref = None
        strong = None
        if weak:
            try:
                if is_method:
                    ref = weakref.WeakMethod(callback)
                else:
                    ref = weakref.ref(callback)
            except TypeError:
                strong = callback
        else:
            strong = callback

        self._subs[token] = {"token": token, "topic": topic,
                             "ref": ref, "strong": strong, "key": key}
        d[key] = token
        return token

    def unsubscribe(self, token: int) -> bool:
        if token in self._subs:
            self._drop(token)
            return True
        return False

    def emit(self, topic: str, *args, **kwargs) -> dict:
        self._check_topic(topic)
        self._purge()

        entries = [e for e in self._subs.values() if e["topic"] == topic]
        entries.sort(key=lambda e: e["token"])

        delivered = 0
        failed = []

        for e in entries:
            token = e["token"]
            if token not in self._subs:
                continue
            if e["ref"] is not None:
                cb = e["ref"]()
                if cb is None:
                    continue
            else:
                cb = e["strong"]
            try:
                cb(*args, **kwargs)
                delivered += 1
            except Exception:
                failed.append(token)

        return {"delivered": delivered, "failed": failed}

    def subscriber_count(self, topic: str) -> int:
        self._check_topic(topic)
        self._purge()
        return sum(1 for e in self._subs.values() if e["topic"] == topic)

    def live_topics(self) -> list[str]:
        self._purge()
        return sorted({e["topic"] for e in self._subs.values()})


def create_weak_event_bus() -> "WeakEventBus":
    return WeakEventBus()
```

## ADV_10　循环引用回收与复活终结（对抗专题 · 极难（Extreme））

```python
import heapq


def simulate_gc_cycle(root_ids: set[str], nodes: dict[str, dict]) -> dict:
    alive = set(nodes.keys())

    rc = {i: 0 for i in alive}
    for _i, nd in nodes.items():
        for t in (nd.get("refs") or []):
            if t in rc:
                rc[t] += 1
    for r in root_ids:
        if r in rc:
            rc[r] += 1

    freed = []

    heap = [i for i in alive if rc[i] == 0]
    heapq.heapify(heap)

    while heap:
        i = heapq.heappop(heap)
        if i not in alive or rc[i] != 0:
            continue
        alive.discard(i)
        freed.append({"id": i, "phase": "refcount",
                      "finalizer": bool(nodes[i].get("finalizer", False))})
        for t in (nodes[i].get("refs") or []):
            if t in alive:
                rc[t] -= 1
                if rc[t] == 0:
                    heapq.heappush(heap, t)

    valid_roots = [r for r in root_ids if r in nodes]
    roots_alive = [r for r in valid_roots if r in alive]

    reach = set()
    stack = list(roots_alive)
    while stack:
        u = stack.pop()
        if u in reach or u not in alive:
            continue
        reach.add(u)
        for t in (nodes[u].get("refs") or []):
            if t in alive and t not in reach:
                stack.append(t)

    garbage = alive - reach

    triggers = [i for i in garbage
                if nodes[i].get("finalizer") and nodes[i].get("resurrect")]

    rescued = set()
    for tr in triggers:
        st = [tr]
        seen = set()
        while st:
            u = st.pop()
            if u in seen or u not in garbage:
                continue
            seen.add(u)
            for t in (nodes[u].get("refs") or []):
                if t in garbage and t not in seen:
                    st.append(t)
        rescued |= seen

    to_free = sorted(garbage - rescued)
    for i in to_free:
        freed.append({"id": i, "phase": "gc",
                      "finalizer": bool(nodes[i].get("finalizer", False))})

    final_alive = alive - set(to_free)
    roots_after = sorted(set(valid_roots) | set(triggers))

    return {
        "alive": sorted(final_alive),
        "freed": freed,
        "rescued": sorted(rescued),
        "roots_after": roots_after,
    }
```

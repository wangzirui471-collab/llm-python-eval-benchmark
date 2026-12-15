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

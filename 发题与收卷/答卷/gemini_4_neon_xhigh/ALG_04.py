from collections import deque


def min_partition_cost(nums: list[int], min_len: int, max_len: int, k: int) -> int | None:
    n = len(nums)
    if n == 0:
        return 0
    if min_len < 1 or max_len < min_len:
        return None

    P = [0] * (n + 1)
    for i, v in enumerate(nums):
        P[i + 1] = P[i] + v

    INF = 10**30
    dp0 = [INF] * (n + 1)  # even number of segments
    dp1 = [INF] * (n + 1)  # odd number of segments
    dp0[0] = 0

    dq0 = [deque(), deque(), deque()]  # for transitions from dp0 -> dp1
    dq1 = [deque(), deque(), deque()]  # for transitions from dp1 -> dp0

    for i in range(1, n + 1):
        j_add = i - min_len
        if j_add >= 0:
            rem = j_add % 3
            if dp0[j_add] < INF and j_add < n:
                val0 = dp0[j_add] - P[j_add] - 2 * nums[j_add] - j_add * k
                q = dq0[rem]
                while q and q[-1][1] >= val0:
                    q.pop()
                q.append((j_add, val0))
            if dp1[j_add] < INF:
                val1 = dp1[j_add] + P[j_add] - j_add * k
                q = dq1[rem]
                while q and q[-1][1] >= val1:
                    q.pop()
                q.append((j_add, val1))

        min_j = i - max_len
        for rem in range(3):
            q0 = dq0[rem]
            while q0 and q0[0][0] < min_j:
                q0.popleft()
            q1 = dq1[rem]
            while q1 and q1[0][0] < min_j:
                q1.popleft()

        cur_rem = i % 3
        best0 = INF
        best1 = INF
        for rem in range(3):
            if rem == cur_rem:
                continue
            if dq0[rem] and dq0[rem][0][1] < best0:
                best0 = dq0[rem][0][1]
            if dq1[rem] and dq1[rem][0][1] < best1:
                best1 = dq1[rem][0][1]

        if best0 < INF:
            dp1[i] = best0 + P[i] + i * k
        if best1 < INF:
            dp0[i] = best1 - P[i] + 2 * nums[i - 1] + i * k

    ans = dp1[n] if (n % 2 == 0) else dp0[n]
    return None if ans >= INF else ans

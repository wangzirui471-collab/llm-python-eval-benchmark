from collections import deque


def min_partition_cost(nums: list[int], min_len: int, max_len: int, k: int) -> int | None:
    n = len(nums)
    if n == 0:
        return 0
    if min_len < 1 or max_len < min_len:
        return None
    INF = 1 << 90
    P = [0] * (n + 1)
    acc = 0
    for i, x in enumerate(nums):
        acc += x
        P[i + 1] = acc
    dp_even = [INF] * (n + 1)  # prefix of length i split into an even number of segments
    dp_odd = [INF] * (n + 1)
    dp_even[0] = 0
    # deques[r][c]: sliding-window minima over j with j % 3 == r of the "j-part" of the
    # cost of a segment with parity c (c == 1: odd-numbered segment, c == 0: even-numbered)
    dq = [[deque(), deque()] for _ in range(3)]
    for i in range(1, n + 1):
        j = i - min_len
        if j >= 0:
            r = j % 3
            if dp_even[j] < INF:
                v = dp_even[j] - P[j] - 2 * nums[j] - j * k
                d = dq[r][1]
                while d and d[-1][1] >= v:
                    d.pop()
                d.append((j, v))
            if dp_odd[j] < INF:
                v = dp_odd[j] + P[j] - j * k
                d = dq[r][0]
                while d and d[-1][1] >= v:
                    d.pop()
                d.append((j, v))
        lim = i - max_len
        ri = i % 3
        best_odd = INF
        best_even = INF
        for r in range(3):
            if r == ri:
                continue
            d = dq[r][1]
            while d and d[0][0] < lim:
                d.popleft()
            if d and d[0][1] < best_odd:
                best_odd = d[0][1]
            d = dq[r][0]
            while d and d[0][0] < lim:
                d.popleft()
            if d and d[0][1] < best_even:
                best_even = d[0][1]
        ik = i * k
        if best_odd < INF:
            dp_odd[i] = P[i] + ik + best_odd
        if best_even < INF:
            dp_even[i] = 2 * nums[i - 1] - P[i] + ik + best_even
    ans = dp_odd[n] if n % 2 == 0 else dp_even[n]
    return None if ans >= INF else ans

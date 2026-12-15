from collections import deque


def min_partition_cost(nums: list[int], min_len: int, max_len: int, k: int) -> int | None:
    n = len(nums)
    if n == 0:
        return 0
    if min_len < 1 or max_len < min_len:
        return None
    INF = 10 ** 30
    pref = [0] * (n + 1)
    for i, v in enumerate(nums):
        pref[i + 1] = pref[i] + v

    # dp_even[t] / dp_odd[t]: min cost to cover prefix [0, t)
    # with an even / odd number of segments.
    dp_even = [INF] * (n + 1)
    dp_odd = [INF] * (n + 1)
    dp_even[0] = 0

    # Three residue groups of monotone queues for each of the two transitions.
    qa: list[deque] = [deque() for _ in range(3)]
    qb: list[deque] = [deque() for _ in range(3)]

    def insert(l: int) -> None:
        g = l % 3
        if dp_even[l] < INF:
            a = dp_even[l] - pref[l] - 2 * nums[l] - l * k
            q = qa[g]
            while q and q[-1][0] >= a:
                q.pop()
            q.append((a, l))
        if dp_odd[l] < INF:
            b = dp_odd[l] + pref[l] - l * k
            q = qb[g]
            while q and q[-1][0] >= b:
                q.pop()
            q.append((b, l))

    for t in range(1, n + 1):
        lo = t - max_len
        hi = t - min_len
        if hi >= 0 and hi <= n - 1:
            insert(hi)
        for g in range(3):
            q = qa[g]
            while q and q[0][1] < lo:
                q.popleft()
            q = qb[g]
            while q and q[0][1] < lo:
                q.popleft()
        skip = t % 3
        best_a = INF
        best_b = INF
        for g in range(3):
            if g == skip:
                continue
            if qa[g] and qa[g][0][0] < best_a:
                best_a = qa[g][0][0]
            if qb[g] and qb[g][0][0] < best_b:
                best_b = qb[g][0][0]
        tk = t * k
        if best_a < INF:
            dp_odd[t] = pref[t] + tk + best_a
        if best_b < INF:
            dp_even[t] = -pref[t] + 2 * nums[t - 1] + tk + best_b

    ans = dp_odd[n] if n % 2 == 0 else dp_even[n]
    return None if ans >= INF else ans

from collections import deque


def min_partition_cost(nums: list[int], min_len: int, max_len: int, k: int) -> int | None:
    n = len(nums)
    if n == 0:
        return 0
    if min_len < 1 or max_len < min_len:
        return None
    prefix = [0] * (n + 1)
    for i, value in enumerate(nums):
        prefix[i + 1] = prefix[i] + value
    inf = 10 ** 100
    dp = [[inf, inf] for _ in range(n + 1)]
    dp[0][0] = 0
    queues = [[deque() for _ in range(3)] for _ in range(2)]
    for i in range(1, n + 1):
        add = i - min_len
        lower = i - max_len
        if add >= 0:
            for parity in (0, 1):
                if dp[add][parity] == inf:
                    continue
                if parity == 0:
                    value = dp[add][0] - prefix[add] - 2 * nums[add] - add * k
                else:
                    value = dp[add][1] + prefix[add] - add * k
                queue = queues[parity][add % 3]
                while queue and queue[-1][1] >= value:
                    queue.pop()
                queue.append((add, value))
        for parity in (0, 1):
            for residue in range(3):
                queue = queues[parity][residue]
                while queue and queue[0][0] < lower:
                    queue.popleft()
        forbidden = i % 3
        best0 = inf
        best1 = inf
        for residue in range(3):
            if residue == forbidden:
                continue
            if queues[0][residue]:
                best0 = min(best0, queues[0][residue][0][1])
            if queues[1][residue]:
                best1 = min(best1, queues[1][residue][0][1])
        if best0 != inf:
            dp[i][1] = best0 + prefix[i] + i * k
        if best1 != inf:
            dp[i][0] = best1 - prefix[i] + 2 * nums[i - 1] + i * k
    target = 1 if n % 2 == 0 else 0
    return None if dp[n][target] == inf else dp[n][target]

from collections import deque
from heapq import heappop, heappush


def min_partition_cost(nums: list[int], min_len: int, max_len: int, k: int) -> int | None:
    n = len(nums)
    if n == 0:
        return 0
    if min_len < 1 or max_len < min_len:
        return None
    inf = 10**40
    prefix = [0]
    for value in nums:
        prefix.append(prefix[-1] + value)
    odd = [inf] * (n + 1)   # odd number of segments covering prefix i
    even = [inf] * (n + 1)  # even number of segments
    even[0] = 0
    # Six monotone queues: source parity (0=even,1=odd), l modulo 3.
    queues = [[deque() for _ in range(3)] for _ in range(2)]

    def add_candidate(source_parity, residue, position, value):
        q = queues[source_parity][residue]
        while q and q[-1][1] >= value:
            q.pop()
        q.append((position, value))

    for i in range(1, n + 1):
        l = i - min_len
        if l >= 0:
            if even[l] < inf:
                value = even[l] - prefix[l] - 2 * nums[l] - l * k
                add_candidate(0, l % 3, l, value)
            if odd[l] < inf:
                value = odd[l] + prefix[l] - l * k
                add_candidate(1, l % 3, l, value)
        lower = i - max_len
        for parity in (0, 1):
            for residue in range(3):
                q = queues[parity][residue]
                while q and q[0][0] < lower:
                    q.popleft()
        best_odd = inf
        best_even = inf
        for residue in range(3):
            if residue == i % 3:
                continue
            if queues[0][residue]:
                best_odd = min(best_odd, queues[0][residue][0][1])
            if queues[1][residue]:
                best_even = min(best_even, queues[1][residue][0][1])
        if best_odd < inf:
            odd[i] = prefix[i] + i * k + best_odd
        if best_even < inf:
            even[i] = -prefix[i] + 2 * nums[i - 1] + i * k + best_even
    answer = odd[n] if n % 2 == 0 else even[n]
    return None if answer >= inf // 2 else answer

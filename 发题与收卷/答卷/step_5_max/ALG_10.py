from collections import deque
from heapq import heappop, heappush


def sum_weird_subarray_scores(nums: list[int]) -> int:
    n = len(nums)
    if n < 2:
        return 0
    mod = 1_000_000_007
    prefix_index = [0]
    coeff_prefix = [0]
    coeff_index_prefix = [0]
    parity_coeff = [[0], [0]]
    parity_coeff_index = [[0], [0]]
    for i, value in enumerate(nums):
        coeff = 2 if i % 2 else -1
        prefix_index.append(prefix_index[-1] + i)
        coeff_prefix.append(coeff_prefix[-1] + coeff)
        coeff_index_prefix.append(coeff_index_prefix[-1] + coeff * (i + 1))
        for p in (0, 1):
            parity_coeff[p].append(parity_coeff[p][-1] + (coeff if i % 2 == p else 0))
            parity_coeff_index[p].append(parity_coeff_index[p][-1] + (coeff * (i + 1) if i % 2 == p else 0))

    total = 0
    # First maximum: previous >= value, next >= value.
    previous_ge = [-1] * n
    next_ge = [n] * n
    stack = []
    for i, value in enumerate(nums):
        while stack and nums[stack[-1]] < value:
            stack.pop()
        previous_ge[i] = stack[-1] if stack else -1
        stack.append(i)
    stack = []
    for i in range(n - 1, -1, -1):
        while stack and nums[stack[-1]] <= nums[i]:
            stack.pop()
        next_ge[i] = stack[-1] if stack else n
        stack.append(i)
    for p, value in enumerate(nums):
        left = previous_ge[p] + 1
        right = next_ge[p] - 1
        count_left = p - left + 1
        sum_left = count_left * (p + 1) - (prefix_index[p + 1] - prefix_index[left])
        sum_right = coeff_prefix[right + 1] - coeff_prefix[p]
        total += value * sum_left * sum_right

    # Last minimum: previous < value, next <= value.
    previous_lt = [-1] * n
    next_le = [n] * n
    stack = []
    for i, value in enumerate(nums):
        while stack and nums[stack[-1]] >= value:
            stack.pop()
        previous_lt[i] = stack[-1] if stack else -1
        stack.append(i)
    stack = []
    for i in range(n - 1, -1, -1):
        while stack and nums[stack[-1]] > nums[i]:
            stack.pop()
        next_le[i] = stack[-1] if stack else n
        stack.append(i)
    for q, value in enumerate(nums):
        left = previous_lt[q] + 1
        right = next_le[q] - 1
        count_left = q - left + 1
        count_even_left = (count_left + ((left & 1) == 0)) // 2
        count_odd_left = count_left - count_even_left
        for rpar in (0, 1):
            sum_right = ((parity_coeff_index[rpar][right + 1] - parity_coeff_index[rpar][q])
                         - q * (parity_coeff[rpar][right + 1] - parity_coeff[rpar][q]))
            factor = (count_even_left - count_odd_left) if rpar == 0 else (count_odd_left - count_even_left)
            total += value * sum_right * factor
    for i, value in enumerate(nums):
        coeff = 2 if i % 2 else -1
        total -= coeff * 2 * value
    return total % mod

def sum_weird_subarray_scores(nums: list[int]) -> int:
    n = len(nums)
    if n < 2:
        return 0

    def coefficient(index):
        return 2 if index % 2 else -1

    def parity_count(left, right, parity):
        first = left + ((parity - left) % 2)
        if first > right:
            return 0
        return (right - first) // 2 + 1

    def coefficient_sum(left, right):
        total = 0
        for parity in (0, 1):
            count = parity_count(left, right - 1, parity)
            total += count * (2 if parity else -1)
        return total

    def weighted_distance_sum(start, end, parity):
        first = start + ((parity - start) % 2)
        if first >= end:
            return 0
        count = (end - 1 - first) // 2 + 1
        last = first + 2 * (count - 1)
        distances = count * ((first - start + 1) + (last - start + 1)) // 2
        return distances * (2 if parity else -1)

    previous_ge = [-1] * n
    next_greater = [n] * n
    stack = []
    for i, value in enumerate(nums):
        while stack and nums[stack[-1]] < value:
            stack.pop()
        if stack:
            previous_ge[i] = stack[-1]
        stack.append(i)
    stack = []
    for i, value in enumerate(nums):
        while stack and nums[stack[-1]] < value:
            next_greater[stack.pop()] = i
        stack.append(i)
    maximum_total = 0
    for position, value in enumerate(nums):
        left_count = position - previous_ge[position]
        distance_sum = left_count * (left_count + 1) // 2
        maximum_total += value * (
            distance_sum * coefficient_sum(position, next_greater[position])
            - coefficient(position)
        )

    previous_less = [-1] * n
    next_less_equal = [n] * n
    stack = []
    for i, value in enumerate(nums):
        while stack and nums[stack[-1]] >= value:
            stack.pop()
        if stack:
            previous_less[i] = stack[-1]
        stack.append(i)
    stack = []
    for i, value in enumerate(nums):
        while stack and nums[stack[-1]] >= value:
            next_less_equal[stack.pop()] = i
        stack.append(i)
    minimum_total = 0
    for position, value in enumerate(nums):
        left = previous_less[position] + 1
        even_count = parity_count(left, position, 0)
        odd_count = parity_count(left, position, 1)
        total = (even_count - odd_count) * weighted_distance_sum(
            position, next_less_equal[position], 0
        )
        total += (odd_count - even_count) * weighted_distance_sum(
            position, next_less_equal[position], 1
        )
        total -= coefficient(position)
        minimum_total += value * total
    return (maximum_total + minimum_total) % 1_000_000_007

def sum_weird_subarray_scores(nums: list[int]) -> int:
    MOD = 1_000_000_007
    n = len(nums)
    if n < 2:
        return 0
    total = 0
    mx_stack: list[list[int]] = []  # [idx, value, full_contribution]
    mx_sum = 0                        # sum of full contributions of non-top entries
    mn_stack: list[list[int]] = []    # [idx, value, d]
    s1 = [0, 0]                       # per parity of idx: sum of values (non-top entries with odd d)
    s2 = [0, 0]                       # per parity of idx: sum of value * (1 - idx)
    for r in range(n):
        v = nums[r]

        # ---- maximum part (leftmost occurrence representative) ----
        first = True
        while mx_stack and mx_stack[-1][1] < v:
            e = mx_stack.pop()
            if not first:
                mx_sum -= e[2]
            first = False
        if first and mx_stack:
            mx_sum += mx_stack[-1][2]  # previous top becomes a full-range entry
        below = mx_stack[-1][0] if mx_stack else -1
        d = r - below
        tri = d * (d + 1) // 2
        mx_stack.append([r, v, v * tri])
        max_term = mx_sum + v * (tri - 1)

        # ---- minimum part (rightmost occurrence representative) ----
        first = True
        while mn_stack and mn_stack[-1][1] >= v:
            e = mn_stack.pop()
            if not first and e[2] & 1:
                p = e[0] & 1
                s1[p] -= e[1]
                s2[p] -= e[1] * (1 - e[0])
            first = False
        if first and mn_stack:
            e = mn_stack[-1]
            if e[2] & 1:
                p = e[0] & 1
                s1[p] += e[1]
                s2[p] += e[1] * (1 - e[0])
        below = mn_stack[-1][0] if mn_stack else -1
        d = r - below
        mn_stack.append([r, v, d])
        pr = r & 1
        min_term = r * (s1[pr] - s1[pr ^ 1]) + (s2[pr] - s2[pr ^ 1])
        if d % 2 == 0:
            min_term -= v  # top entry with even d: l in (below, r-1] majority parity != parity(r)

        total += (2 if r & 1 else -1) * (max_term + min_term)
    return total % MOD

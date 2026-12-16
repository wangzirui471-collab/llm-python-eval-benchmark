def sum_weird_subarray_scores(nums: list[int]) -> int:
    MOD = 1_000_000_007
    n = len(nums)
    if n <= 1:
        return 0

    # Max (first occurrence): left strictly <, right <=
    left_max = [-1] * n
    right_max = [n] * n
    st: list[int] = []
    for i in range(n):
        while st and nums[st[-1]] < nums[i]:
            right_max[st.pop()] = i
        left_max[i] = st[-1] if st else -1
        st.append(i)

    # Min (last occurrence): left >=, right >
    left_min = [-1] * n
    right_min = [n] * n
    st.clear()
    for i in range(n):
        while st and nums[st[-1]] >= nums[i]:
            right_min[st.pop()] = i
        left_min[i] = st[-1] if st else -1
        st.append(i)

    def count_parity(lo: int, hi: int) -> tuple[int, int]:
        if lo > hi:
            return 0, 0
        total = hi - lo + 1
        even = (hi // 2) - ((lo - 1) // 2)
        return even, total - even

    def sum_arith_parity(lo: int, hi: int, parity: int) -> int:
        # sum of x in [lo, hi] with x % 2 == parity
        first = lo if (lo & 1) == parity else lo + 1
        last = hi if (hi & 1) == parity else hi - 1
        if first > last:
            return 0
        cnt = (last - first) // 2 + 1
        return cnt * (first + last) // 2

    ans = 0
    for i, val in enumerate(nums):
        vmod = val % MOD
        # 1. Max contribution: coeff(r) * val * (i - l + 1)
        l_cnt = i - left_max[i]
        sum_l = l_cnt * (l_cnt + 1) // 2
        r_even, r_odd = count_parity(i, right_max[i] - 1)
        sum_coeff_r = 2 * r_odd - r_even
        ans = (ans + vmod * (sum_l % MOD) * (sum_coeff_r % MOD)) % MOD

        # 2. Min contribution: coeff(r) * val * (r - i + 1) * (1 if l%2==r%2 else -1)
        l_even, l_odd = count_parity(left_min[i] + 1, i)
        r_lo, r_hi = i, right_min[i] - 1
        r_even_cnt, r_odd_cnt = count_parity(r_lo, r_hi)
        sum_r_even = sum_arith_parity(r_lo, r_hi, 0) - (i - 1) * r_even_cnt
        sum_r_odd = sum_arith_parity(r_lo, r_hi, 1) - (i - 1) * r_odd_cnt

        # For even r: coeff = -1, sign = +1 if l even else -1 -> (l_even - l_odd) * (-1) * sum_r_even
        # For odd r: coeff = +2, sign = +1 if l odd else -1 -> (l_odd - l_even) * (+2) * sum_r_odd
        term_min = (l_odd - l_even) * (sum_r_even + 2 * sum_r_odd)
        ans = (ans + vmod * (term_min % MOD)) % MOD

        # Subtract single-element subarray [i, i]: coeff(i) * (val * 1 + val * 1)
        c_i = 2 if (i & 1) else -1
        ans = (ans - c_i * 2 * vmod) % MOD

    return ans % MOD

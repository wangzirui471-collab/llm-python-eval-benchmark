def sum_weird_subarray_scores(nums: list[int]) -> int:
    n = len(nums)
    if n < 2:
        return 0
    MOD = 1_000_000_007

    # coeff(r) = -1 for even r, 2 for odd r
    pc = [0] * (n + 1)
    sc = [0] * (n + 1)
    sd = [0] * (n + 1)
    for r in range(n):
        c = 2 if r & 1 else -1
        sign = 1 if r % 2 == 0 else -1
        pc[r + 1] = pc[r] + c
        sc[r + 1] = sc[r] + c * sign
        sd[r + 1] = sd[r] + c * sign * r

    lmax = [0] * n
    rmax = [0] * n
    lmin = [0] * n
    rmin = [0] * n
    st: list[int] = []
    for i in range(n):
        a = nums[i]
        while st and nums[st[-1]] < a:
            st.pop()
        lmax[i] = st[-1] + 1 if st else 0
        st.append(i)
    st.clear()
    for i in range(n - 1, -1, -1):
        a = nums[i]
        while st and nums[st[-1]] <= a:
            st.pop()
        rmax[i] = st[-1] - 1 if st else n - 1
        st.append(i)
    st.clear()
    for i in range(n):
        a = nums[i]
        while st and nums[st[-1]] >= a:
            st.pop()
        lmin[i] = st[-1] + 1 if st else 0
        st.append(i)
    st.clear()
    for i in range(n - 1, -1, -1):
        a = nums[i]
        while st and nums[st[-1]] > a:
            st.pop()
        rmin[i] = st[-1] - 1 if st else n - 1
        st.append(i)

    total = 0
    for p in range(n):
        L = lmax[p]
        R = rmax[p]
        x = p - L + 1
        sr = pc[R + 1] - pc[p]
        cp = 2 if p & 1 else -1
        total += nums[p] * (sr * (x * (x + 1) // 2) - cp)

    for q in range(n):
        L = lmin[q]
        R = rmin[q]
        length = q - L + 1
        e = 0
        if length & 1:
            e = 1 if L % 2 == 0 else -1
        inner = (sd[R + 1] - sd[q]) - (q - 1) * (sc[R + 1] - sc[q])
        cq = 2 if q & 1 else -1
        total += nums[q] * (e * inner - cq)

    return total % MOD

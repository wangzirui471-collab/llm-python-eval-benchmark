def sum_weird_subarray_scores(nums: list[int]) -> int:
    MOD = 1_000_000_007
    n = len(nums)
    if n < 2:
        return 0

    prevGE = [-1] * n
    nextGreater = [n] * n
    prevLT = [-1] * n
    nextLE = [n] * n

    st = []
    for i in range(n):
        v = nums[i]
        while st and nums[st[-1]] < v:
            st.pop()
        prevGE[i] = st[-1] if st else -1
        st.append(i)

    st = []
    for i in range(n - 1, -1, -1):
        v = nums[i]
        while st and nums[st[-1]] <= v:
            st.pop()
        nextGreater[i] = st[-1] if st else n
        st.append(i)

    st = []
    for i in range(n):
        v = nums[i]
        while st and nums[st[-1]] >= v:
            st.pop()
        prevLT[i] = st[-1] if st else -1
        st.append(i)

    st = []
    for i in range(n - 1, -1, -1):
        v = nums[i]
        while st and nums[st[-1]] > v:
            st.pop()
        nextLE[i] = st[-1] if st else n
        st.append(i)

    PC = [0] * (n + 1)    # coeff 前缀和
    PA = [0] * (n + 1)    # (-1)^r 前缀和
    PW = [0] * (n + 1)    # coeff*(-1)^r 前缀和
    PWR = [0] * (n + 1)   # coeff*(-1)^r*r 前缀和
    for r in range(n):
        c = 2 if (r & 1) else -1
        sg = -1 if (r & 1) else 1
        PC[r + 1] = PC[r] + c
        PA[r + 1] = PA[r] + sg
        PW[r + 1] = PW[r] + c * sg
        PWR[r + 1] = PWR[r] + c * sg * r

    total = 0
    for i in range(n):
        v = nums[i]
        ci = 2 if (i & 1) else -1

        # ---- 最大值最左位置 p = i ----
        cntL = i - prevGE[i]
        hi = nextGreater[i] - 1
        sumL = cntL * (cntL + 1) // 2
        Sr = PC[hi + 1] - PC[i]
        total += v * (sumL * Sr - ci)

        # ---- 最小值最右位置 q = i ----
        lo = prevLT[i] + 1
        hi2 = nextLE[i] - 1
        sumLalt = PA[i + 1] - PA[lo]
        sumRterm = (PWR[hi2 + 1] - PWR[i]) - (i - 1) * (PW[hi2 + 1] - PW[i])
        total += v * (sumLalt * sumRterm - ci)

    return total % MOD

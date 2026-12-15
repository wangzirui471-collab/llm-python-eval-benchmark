from bisect import bisect_left


def schedule_cooling_jobs(jobs: list[tuple[int, int, int, int]]) -> int:
    valid = [j for j in jobs if j[0] < j[1]]
    n = len(valid)
    if n == 0:
        return 0
    valid.sort(key=lambda x: x[0])
    starts = [j[0] for j in valid]

    # dp_odd[i]: best obtainable from valid[i:] when the next picked job
    #            would be at an odd (1st, 3rd, ...) position.
    # dp_even[i]: same for an even position. Both allow picking nothing.
    dp_odd = [0] * (n + 1)
    dp_even = [0] * (n + 1)

    for i in range(n - 1, -1, -1):
        s, e, w, t = valid[i]
        if t % 2 == 0:
            need = e + (e - s)
        else:
            need = s + 1 if s + 1 > e - 1 else e - 1
        j = bisect_left(starts, need, i + 1)
        odd_gain = w
        even_gain = w // 2 if w >= 0 else -w
        a = w + dp_even[j]
        b = even_gain + dp_odd[j]
        dp_odd[i] = a if a > dp_odd[i + 1] else dp_odd[i + 1]
        dp_even[i] = b if b > dp_even[i + 1] else dp_even[i + 1]
    return dp_odd[0]

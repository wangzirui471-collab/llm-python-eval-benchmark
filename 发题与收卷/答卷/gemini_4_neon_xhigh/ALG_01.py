import heapq


def schedule_cooling_jobs(jobs: list[tuple[int, int, int, int]]) -> int:
    valid_jobs = [job for job in jobs if job[0] < job[1]]
    if not valid_jobs:
        return 0
    valid_jobs.sort(key=lambda x: x[0])

    best_even = 0
    best_odd: int | None = None
    ans = 0
    pending: list[tuple[int, int, int | None]] = []

    for s, e, w, t in valid_jobs:
        while pending and pending[0][0] <= s:
            _, cand_odd, cand_even = heapq.heappop(pending)
            if best_odd is None or cand_odd > best_odd:
                best_odd = cand_odd
            if cand_even is not None and cand_even > best_even:
                best_even = cand_even

        dp_odd = best_even + w
        if dp_odd > ans:
            ans = dp_odd

        if best_odd is not None:
            even_contrib = (w // 2) if w >= 0 else -w
            dp_even: int | None = best_odd + even_contrib
            if dp_even > ans:
                ans = dp_even
        else:
            dp_even = None

        ready_time = e + (e - s) if t % 2 == 0 else max(s + 1, e - 1)
        heapq.heappush(pending, (ready_time, dp_odd, dp_even))

    return ans

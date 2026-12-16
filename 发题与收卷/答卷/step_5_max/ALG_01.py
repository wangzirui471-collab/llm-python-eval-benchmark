from collections import deque
from heapq import heappop, heappush


def schedule_cooling_jobs(jobs: list[tuple[int, int, int, int]]) -> int:
    valid = [(s, e, w, t) for s, e, w, t in jobs if s < e]
    valid.sort(key=lambda x: (x[0], x[1]))
    # A job computed at start s can only be a predecessor of jobs starting
    # strictly later.  Its activation time is the earliest legal next start.
    pending = []
    negative_infinity = -10**100
    best_odd = negative_infinity   # best sequence ending at an odd position
    best_even = negative_infinity  # best sequence ending at an even position
    answer = 0
    for s, e, w, tag in valid:
        while pending and pending[0][0] <= s:
            _, odd_value, even_value = heappop(pending)
            if odd_value > best_odd:
                best_odd = odd_value
            if even_value > best_even:
                best_even = even_value
        odd_value = w + max(0, best_even)
        if tag % 2 == 0:
            even_contribution = w // 2 if w >= 0 else -w
            activation = e + (e - s)
        else:
            even_contribution = w // 2 if w >= 0 else -w
            activation = max(s + 1, e - 1)
        even_value = (even_contribution + best_odd
                      if best_odd != negative_infinity else negative_infinity)
        if odd_value > answer:
            answer = odd_value
        if even_value > answer:
            answer = even_value
        heappush(pending, (activation, odd_value, even_value))
    return answer

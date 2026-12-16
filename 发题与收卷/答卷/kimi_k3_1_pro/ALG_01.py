class _FenwickMax:
    def __init__(self, size):
        self.tree = [-10 ** 100] * (size + 1)

    def update(self, index, value):
        index += 1
        while index < len(self.tree):
            if value > self.tree[index]:
                self.tree[index] = value
            index += index & -index

    def query(self, index):
        index += 1
        result = -10 ** 100
        while index > 0:
            if self.tree[index] > result:
                result = self.tree[index]
            index -= index & -index
        return result


def schedule_cooling_jobs(jobs: list[tuple[int, int, int, int]]) -> int:
    valid = [job for job in jobs if job[0] < job[1]]
    if not valid:
        return 0
    ordered = sorted(enumerate(valid), key=lambda item: (item[1][0], item[0]))
    keys = []
    for s, e, _, tag in valid:
        keys.append(2 * e - s if tag % 2 == 0 else max(s + 1, e - 1))
    coordinates = sorted(set(keys))
    compression = {value: i for i, value in enumerate(coordinates)}
    pending = sorted(range(len(valid)), key=lambda i: (keys[i], i))
    trees = [_FenwickMax(len(coordinates)), _FenwickMax(len(coordinates))]
    dp = [[-10 ** 100, -10 ** 100] for _ in valid]
    cursor = 0
    answer = 0
    neg = -10 ** 100
    for original, (s, e, weight, tag) in ordered:
        while cursor < len(pending) and keys[pending[cursor]] <= s:
            j = pending[cursor]
            position = compression[keys[j]]
            for parity in (0, 1):
                if dp[j][parity] != neg:
                    trees[parity].update(position, dp[j][parity])
            cursor += 1
        even_position_score = weight // 2 if weight >= 0 else -weight
        best_even_previous = trees[0].query(_bisect_right(coordinates, s) - 1)
        best_odd_previous = trees[1].query(_bisect_right(coordinates, s) - 1)
        dp[original][1] = weight
        if best_even_previous != neg:
            dp[original][1] = max(dp[original][1], best_even_previous + weight)
        if best_odd_previous != neg:
            dp[original][0] = best_odd_previous + even_position_score
        answer = max(answer, dp[original][0], dp[original][1])
    return answer


def _bisect_right(values, target):
    lo, hi = 0, len(values)
    while lo < hi:
        mid = (lo + hi) // 2
        if values[mid] <= target:
            lo = mid + 1
        else:
            hi = mid
    return lo

from bisect import bisect_left, bisect_right


class _Fenwick:
    def __init__(self, size):
        self.tree = [0] * (size + 1)

    def add(self, index, value):
        index += 1
        while index < len(self.tree):
            self.tree[index] += value
            index += index & -index

    def sum(self, end):
        result = 0
        while end > 0:
            result += self.tree[end]
            end -= end & -end
        return result


def solve_window_dominance(
    points: list[tuple[int, int, int]],
    queries: list[tuple[int, int, int]],
) -> list[int]:
    groups = {}
    for x, y, value in points:
        key = (x, y)
        if key not in groups:
            groups[key] = [0, 0]
        groups[key][0] += 1
        groups[key][1] ^= value
    survivors = []
    for (x, y), (count, value) in groups.items():
        if count % 2:
            signed = value if (x + y) % 2 == 0 else -value
            survivors.append((x, y, signed))
    answers = [0] * len(queries)
    if not survivors:
        return answers
    ys = sorted({y for _, y, _ in survivors})
    y_index = {y: i for i, y in enumerate(ys)}

    ordered_points = sorted(survivors, key=lambda point: point[0])
    ordered_queries = sorted(
        ((qx, qy, (qx + qy) % 2, i) for i, (qx, qy, mode) in enumerate(queries) if mode == 0),
        key=lambda query: query[0],
    )
    bit = _Fenwick(len(ys))
    cursor = 0
    for qx, qy, parity, index in ordered_queries:
        while cursor < len(ordered_points) and ordered_points[cursor][0] <= qx:
            x, y, value = ordered_points[cursor]
            bit.add(y_index[y], value)
            cursor += 1
        total = bit.sum(bisect_right(ys, qy))
        answers[index] = total if parity == 0 else -total

    ordered_points.sort(key=lambda point: point[0], reverse=True)
    ordered_queries = sorted(
        ((qx, qy, (qx + qy) % 2, i) for i, (qx, qy, mode) in enumerate(queries) if mode == 1),
        key=lambda query: query[0],
        reverse=True,
    )
    bit = _Fenwick(len(ys))
    cursor = 0
    for qx, qy, parity, index in ordered_queries:
        while cursor < len(ordered_points) and ordered_points[cursor][0] >= qx:
            x, y, value = ordered_points[cursor]
            bit.add(y_index[y], value)
            cursor += 1
        total = bit.sum(bisect_left(ys, qy))
        answers[index] = total if parity == 0 else -total
    return answers

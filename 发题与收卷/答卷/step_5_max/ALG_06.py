from collections import deque
from heapq import heappop, heappush


def solve_window_dominance(
    points: list[tuple[int, int, int]],
    queries: list[tuple[int, int, int]],
) -> list[int]:
    groups = {}
    for x, y, value in points:
        key = (x, y)
        count, xor_value = groups.get(key, (0, 0))
        groups[key] = (count + 1, xor_value ^ value)
    survivors = [(x, y, value) for (x, y), (count, value) in groups.items() if count % 2]
    ys = sorted({y for _, y, _ in survivors})
    y_index = {y: i + 1 for i, y in enumerate(ys)}
    size = len(ys)

    class Fenwick:
        def __init__(self):
            self.tree = [0] * (size + 1)

        def add(self, index, value):
            while index <= size:
                self.tree[index] += value
                index += index & -index

        def sum(self, index):
            result = 0
            while index:
                result += self.tree[index]
                index -= index & -index
            return result

    bits = [Fenwick(), Fenwick()]
    answer = [0] * len(queries)
    order0 = sorted(range(len(survivors)), key=lambda i: survivors[i][0])
    query0 = sorted((q for q in range(len(queries)) if queries[q][2] == 0),
                    key=lambda q: queries[q][0])
    pointer = 0
    for qi in query0:
        qx, qy, _ = queries[qi]
        while pointer < len(order0) and survivors[order0[pointer]][0] <= qx:
            x, y, value = survivors[order0[pointer]]
            bits[(x + y) & 1].add(y_index[y], value)
            pointer += 1
        # Prefix over y <= qy, including coordinates absent from the points.
        import bisect
        pos = bisect.bisect_right(ys, qy)
        same = bits[(qx + qy) & 1].sum(pos)
        other = bits[1 - ((qx + qy) & 1)].sum(pos)
        answer[qi] = same - other
    order1 = sorted(range(len(survivors)), key=lambda i: -survivors[i][0])
    query1 = sorted((q for q in range(len(queries)) if queries[q][2] == 1),
                    key=lambda q: -queries[q][0])
    bits = [Fenwick(), Fenwick()]
    pointer = 0
    import bisect
    for qi in query1:
        qx, qy, _ = queries[qi]
        while pointer < len(order1) and survivors[order1[pointer]][0] >= qx:
            x, y, value = survivors[order1[pointer]]
            bits[(x + y) & 1].add(y_index[y], value)
            pointer += 1
        pos = bisect.bisect_left(ys, qy)
        same = bits[(qx + qy) & 1].sum(pos)
        other = bits[1 - ((qx + qy) & 1)].sum(pos)
        answer[qi] = same - other
    return answer

from collections import deque
from heapq import heappop, heappush


def max_token_harvest(text: str, patterns: list[tuple[str, int, int]]) -> int:
    merged = {}
    for pattern, score, flag in patterns:
        old_score, old_flag = merged.get(pattern, (0, 0))
        merged[pattern] = (old_score + score, old_flag ^ flag)
    if not merged:
        return 0
    n = len(text)
    if n == 0:
        return 0
    alphabet = "abcdefghijklmnopqrstuvwxyz"
    goto = [{}]
    terminal = [None]  # node -> (score, flag, length) or None (one merged pattern per node)
    for pattern, (score, flag) in merged.items():
        state = 0
        for char in pattern:
            if char not in goto[state]:
                goto[state][char] = len(goto)
                goto.append({})
                terminal.append(None)
            state = goto[state][char]
        terminal[state] = (score, flag, len(pattern))
    fail = [0] * len(goto)
    # down[node][flag] = (length, score) of the longest matching pattern with
    # that flag along the fail chain (including the node itself).
    down = [[None, None] for _ in goto]
    queue = deque()
    for char in alphabet:
        state = goto[0].get(char)
        if state is not None:
            queue.append(state)
    while queue:
        state = queue.popleft()
        f = fail[state]
        own = terminal[state]
        for flag in (0, 1):
            if own is not None and own[1] == flag:
                down[state][flag] = (own[2], own[0])
            else:
                down[state][flag] = down[f][flag]
        for char, nxt in goto[state].items():
            queue.append(nxt)
            ff = fail[state]
            while ff and char not in goto[ff]:
                ff = fail[ff]
            fail[nxt] = goto[ff].get(char, 0)
    negative_infinity = -(10 ** 18)
    # category = previous_flag * 2 + (previous_length >= 2)
    #   0: flag 0, short   1: flag 0, long
    #   2: flag 1, short   3: flag 1, long
    prefix = [[negative_infinity] * n for _ in range(4)]
    answer = 0
    state = 0
    for r, char in enumerate(text):
        while state and char not in goto[state]:
            state = fail[state]
        state = goto[state].get(char, 0)
        current = [negative_infinity] * 4
        for flag in (0, 1):
            hit = down[state][flag]
            if hit is None:
                continue
            length, score = hit
            l = r - length + 1
            tax = 5 if (l == 0 or r == n - 1) else 0
            delta_zero = -abs(score) if flag == 0 else 2 * score  # previous flag == 0
            delta_one = -abs(score) if flag == 1 else 2 * score   # previous flag == 1
            best = score - tax  # first selected segment
            strict = l - 1  # previous r1 <= strict  <=>  r1 < l (no overlap)
            if strict >= 0:
                if prefix[0][strict] != negative_infinity:
                    best = max(best, prefix[0][strict] + delta_zero - tax)
                if prefix[1][strict] != negative_infinity:
                    best = max(best, prefix[1][strict] + delta_zero - tax)
                if prefix[2][strict] != negative_infinity:
                    best = max(best, prefix[2][strict] + delta_one - tax)
                if prefix[3][strict] != negative_infinity:
                    best = max(best, prefix[3][strict] + delta_one - tax)
            # Shared one character only when both segments have length >= 2
            # and the previous segment has flag 1: r1 <= l (inclusive).
            if length >= 2:
                shared = l
                if prefix[3][shared] != negative_infinity:
                    best = max(best, prefix[3][shared] + delta_one - tax)
            category = flag * 2 + (1 if length >= 2 else 0)
            if best > current[category]:
                current[category] = best
            if best > answer:
                answer = best
        for category in range(4):
            previous = prefix[category][r - 1] if r else negative_infinity
            prefix[category][r] = max(previous, current[category])
    return answer

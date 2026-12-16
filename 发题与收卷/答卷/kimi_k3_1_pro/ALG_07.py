from collections import deque


def max_token_harvest(text: str, patterns: list[tuple[str, int, int]]) -> int:
    n = len(text)
    if n == 0 or not patterns:
        return 0
    merged = {}
    for pattern, score, flag in patterns:
        if pattern in merged:
            old_score, old_flag = merged[pattern]
            merged[pattern] = (old_score + score, old_flag ^ flag)
        else:
            merged[pattern] = (score, flag)
    rules = [(pattern, score, flag) for pattern, (score, flag) in merged.items()]
    transitions = [{}]
    failures = [0]
    terminal = [-1]
    for index, (pattern, _, _) in enumerate(rules):
        node = 0
        for char in pattern:
            nxt = transitions[node].get(char)
            if nxt is None:
                nxt = len(transitions)
                transitions[node][char] = nxt
                transitions.append({})
                failures.append(0)
                terminal.append(-1)
            node = nxt
        terminal[node] = index
    best = [[-1, -1] for _ in transitions]
    queue = deque([0])
    best[0] = [terminal[0] if terminal[0] >= 0 and rules[terminal[0]][2] == 0 else -1,
               terminal[0] if terminal[0] >= 0 and rules[terminal[0]][2] == 1 else -1]
    while queue:
        node = queue.popleft()
        for char, nxt in transitions[node].items():
            if node == 0:
                failures[nxt] = 0
            else:
                fallback = failures[node]
                while fallback and char not in transitions[fallback]:
                    fallback = failures[fallback]
                failures[nxt] = transitions[fallback].get(char, 0)
            queue.append(nxt)
            own = terminal[nxt]
            for flag in (0, 1):
                candidate = own if own >= 0 and rules[own][2] == flag else -1
                inherited = best[failures[nxt]][flag]
                if candidate < 0 or (inherited >= 0 and len(rules[inherited][0]) > len(rules[candidate][0])):
                    candidate = inherited
                best[nxt][flag] = candidate
    neg = float("-inf")
    prefix = [[neg, neg] for _ in range(n)]
    long_one = [neg] * n
    node = 0
    for r, char in enumerate(text):
        while node and char not in transitions[node]:
            node = failures[node]
        node = transitions[node].get(char, 0)
        current = [neg, neg]
        for flag in (0, 1):
            rule_index = best[node][flag]
            if rule_index < 0:
                continue
            pattern, score, _ = rules[rule_index]
            length = len(pattern)
            left = r - length + 1
            tax = 5 if left == 0 or r == n - 1 else 0
            value = score - tax
            if left > 0:
                previous = prefix[left - 1]
                for previous_flag in (0, 1):
                    if previous[previous_flag] == neg:
                        continue
                    addition = -abs(score) if previous_flag == flag else 2 * score
                    value = max(value, previous[previous_flag] + addition - tax)
                if length >= 2 and long_one[left] != neg:
                    addition = -abs(score) if flag == 1 else 2 * score
                    value = max(value, long_one[left] + addition - tax)
            current[flag] = value
            if flag == 1 and length >= 2:
                long_one[r] = max(long_one[r], value)
        for flag in (0, 1):
            prefix[r][flag] = current[flag]
            if r > 0:
                prefix[r][flag] = max(prefix[r][flag], prefix[r - 1][flag])
    return int(max(0, prefix[-1][0], prefix[-1][1]))

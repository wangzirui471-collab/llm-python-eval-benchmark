def safe_glob_match(pattern: str, text: str) -> bool:
    if not isinstance(pattern, str) or not isinstance(text, str):
        raise ValueError("pattern and text must be strings")

    def parse_class(start):
        index = start
        negate = False
        if index < len(pattern) and pattern[index] == "!":
            negate = True
            index += 1
        items = []
        while True:
            if index >= len(pattern):
                raise ValueError("unterminated character class")
            char = pattern[index]
            if char == "]":
                if not items:
                    raise ValueError("empty character class")
                index += 1
                break
            if char == "\\":
                index += 1
                if index >= len(pattern):
                    raise ValueError("dangling escape")
                items.append((pattern[index], True))
                index += 1
            else:
                items.append((char, False))
                index += 1
        chars = set()
        ranges = []
        position = 0
        while position < len(items):
            char, escaped = items[position]
            if (
                position + 2 < len(items)
                and items[position + 1] == ("-", False)
                and not escaped
            ):
                low = ord(char)
                high = ord(items[position + 2][0])
                if low > high:
                    raise ValueError("reversed character range")
                ranges.append((low, high))
                position += 3
            else:
                chars.add(char)
                position += 1
        return ("class", frozenset(chars), tuple(ranges), negate), index

    def parse_sequence(start, stops):
        index = start
        tokens = []
        while index < len(pattern):
            char = pattern[index]
            if char in stops:
                break
            if char == "\\":
                index += 1
                if index >= len(pattern):
                    raise ValueError("dangling escape")
                tokens.append(("lit", pattern[index]))
                index += 1
            elif char == "*":
                tokens.append(("star",))
                index += 1
            elif char == "?":
                tokens.append(("any",))
                index += 1
            elif char == "[":
                token, index = parse_class(index + 1)
                tokens.append(token)
            elif char == "{":
                token, index = parse_brace(index + 1)
                tokens.append(token)
            elif char == "}":
                raise ValueError("unexpected closing brace")
            else:
                tokens.append(("lit", char))
                index += 1
        return tokens, index

    def parse_brace(start):
        index = start
        branches = []
        while True:
            branch, index = parse_sequence(index, {",", "}"})
            branches.append(branch)
            if index >= len(pattern):
                raise ValueError("unterminated brace")
            if pattern[index] == ",":
                index += 1
                continue
            if pattern[index] == "}":
                index += 1
                break
        if len(branches) == 1 and not branches[0]:
            raise ValueError("empty brace group")
        return ("alt", branches), index

    tokens, position = parse_sequence(0, set())
    if position != len(pattern):
        raise ValueError("malformed pattern")

    epsilon = {}
    consume = {}
    next_node = 0

    def new_node():
        nonlocal next_node
        node = next_node
        next_node += 1
        epsilon[node] = set()
        consume[node] = []
        return node

    def build(sequence):
        start = new_node()
        current = start
        for token in sequence:
            kind = token[0]
            if kind == "lit":
                nxt = new_node()
                literal = token[1]
                consume[current].append(
                    (lambda char, literal=literal: char == literal, nxt)
                )
                current = nxt
            elif kind == "any":
                nxt = new_node()
                consume[current].append((lambda char: True, nxt))
                current = nxt
            elif kind == "class":
                nxt = new_node()
                chars = token[1]
                ranges = token[2]
                negate = token[3]

                def predicate(char, chars=chars, ranges=ranges, negate=negate):
                    hit = char in chars or any(
                        low <= ord(char) <= high for low, high in ranges
                    )
                    return not hit if negate else hit

                consume[current].append((predicate, nxt))
                current = nxt
            elif kind == "star":
                nxt = new_node()
                consume[current].append((lambda char: True, current))
                epsilon[current].add(nxt)
                current = nxt
            else:
                nxt = new_node()
                for branch in token[1]:
                    branch_start, branch_end = build(branch)
                    epsilon[current].add(branch_start)
                    epsilon[branch_end].add(nxt)
                current = nxt
        return start, current

    start, end = build(tokens)

    def closure(states):
        seen = set(states)
        stack = list(states)
        while stack:
            node = stack.pop()
            for nxt in epsilon[node]:
                if nxt not in seen:
                    seen.add(nxt)
                    stack.append(nxt)
        return seen

    active = closure({start})
    for char in text:
        following = set()
        for node in active:
            for predicate, target in consume[node]:
                if predicate(char):
                    following.add(target)
        if not following:
            return False
        active = closure(following)
    return end in active

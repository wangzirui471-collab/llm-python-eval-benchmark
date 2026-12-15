def _parse_class(pattern, i):
    """Parse [...] starting at pattern[i] == '['. Returns (matcher_fn, new_i)."""
    n = len(pattern)
    j = i + 1
    negate = False
    if j < n and pattern[j] == "!":
        negate = True
        j += 1
    chars = set()
    ranges = []
    first = True
    while j < n:
        ch = pattern[j]
        if ch == "]" and not first:
            if not chars and not ranges:
                raise ValueError("empty character class")
            def matcher(c, chars=frozenset(chars), ranges=tuple(ranges), negate=negate):
                inside = c in chars or any(a <= c <= b for a, b in ranges)
                return (not inside) if negate else inside
            return matcher, j + 1
        first = False
        # Parse one element (escaped or literal char).
        if ch == "\\":
            j += 1
            if j >= n:
                raise ValueError("trailing escape in class")
            elem = pattern[j]
            j += 1
        else:
            elem = ch
            j += 1
            # range a-z (dash not at class start/end)
            if j < n and pattern[j] == "-" and j + 1 < n and pattern[j + 1] != "]":
                j += 1
                hi_ch = pattern[j]
                if hi_ch == "\\":
                    j += 1
                    if j >= n:
                        raise ValueError("trailing escape in class")
                    hi_ch = pattern[j]
                j += 1
                if hi_ch < elem:
                    raise ValueError("reversed range")
                ranges.append((elem, hi_ch))
                continue
        chars.add(elem)
    raise ValueError("unterminated character class")


def _split_alts(body):
    """Split brace body on top-level unescaped commas."""
    alts = []
    cur = []
    depth = 0
    i = 0
    n = len(body)
    while i < n:
        ch = body[i]
        if ch == "\\":
            if i + 1 >= n:
                raise ValueError("trailing escape in brace")
            cur.append(body[i:i + 2]); i += 2; continue
        if ch == "{":
            depth += 1; cur.append(ch); i += 1; continue
        if ch == "}":
            depth -= 1; cur.append(ch); i += 1; continue
        if ch == "," and depth == 0:
            alts.append("".join(cur)); cur = []; i += 1; continue
        cur.append(ch); i += 1
    alts.append("".join(cur))
    return alts


def _compile(pattern):
    """Compile pattern to a list of token sequences (alternatives)."""
    def parse(seq):
        tokens = []
        i = 0
        n = len(seq)
        while i < n:
            ch = seq[i]
            if ch == "\\":
                if i + 1 >= n:
                    raise ValueError("trailing escape")
                tokens.append(("lit", seq[i + 1])); i += 2; continue
            if ch == "*":
                tokens.append(("star",)); i += 1; continue
            if ch == "?":
                tokens.append(("any",)); i += 1; continue
            if ch == "[":
                matcher, i = _parse_class(seq, i)
                tokens.append(("class", matcher)); continue
            if ch == "{":
                # find matching close brace
                depth = 1
                j = i + 1
                while j < n and depth:
                    c = seq[j]
                    if c == "\\":
                        j += 2; continue
                    if c == "{":
                        depth += 1
                    elif c == "}":
                        depth -= 1
                    j += 1
                if depth:
                    raise ValueError("unterminated brace")
                body = seq[i + 1:j - 1]
                if body == "":
                    raise ValueError("empty brace")
                alts = _split_alts(body)
                group = []
                for alt in alts:
                    group.extend(parse(alt))
                tokens.append(("group", group))
                i = j
                continue
            if ch == "}":
                raise ValueError("unmatched closing brace")
            tokens.append(("lit", ch)); i += 1
        return tokens
    return [parse(pattern)]


def _expand(tokens):
    """Expand group tokens into a single flat list of simple tokens, where
    'split' marks an alternative boundary. Uses iterative product expansion."""
    variants = [[]]
    for tok in tokens:
        if tok[0] == "group":
            sub = _expand_group(tok[1])
            new = []
            for v in variants:
                for s in sub:
                    new.append(v + s)
            variants = new
        else:
            for v in variants:
                v.append(tok)
    return variants


def _expand_group(tokens):
    variants = [[]]
    for tok in tokens:
        if tok[0] == "group":
            sub = _expand_group(tok[1])
            new = []
            for v in variants:
                for s in sub:
                    new.append(v + s)
            variants = new
        else:
            for v in variants:
                v.append(tok)
    return variants


def _match_seq(tokens, text):
    """DP match: tokens (flat, with star/any/lit/class) against entire text."""
    n, m = len(tokens), len(text)
    # dp[j] = can tokens[0..i] match text[0..j]
    dp = [False] * (m + 1)
    dp[0] = True
    for tok in tokens:
        kind = tok[0]
        ndp = [False] * (m + 1)
        if kind == "star":
            # star matches zero or more chars; prefix-OR of dp
            reach = False
            for j in range(m + 1):
                reach = reach or dp[j]
                ndp[j] = reach
        elif kind == "any":
            for j in range(1, m + 1):
                ndp[j] = dp[j - 1]
        elif kind == "lit":
            c = tok[1]
            for j in range(1, m + 1):
                ndp[j] = dp[j - 1] and text[j - 1] == c
        elif kind == "class":
            fn = tok[1]
            for j in range(1, m + 1):
                ndp[j] = dp[j - 1] and fn(text[j - 1])
        dp = ndp
    return dp[m]


def safe_glob_match(pattern: str, text: str) -> bool:
    alternatives = _compile(pattern)
    for tokens in alternatives:
        variants = _expand(tokens)
        for flat in variants:
            if _match_seq(flat, text):
                return True
    return False

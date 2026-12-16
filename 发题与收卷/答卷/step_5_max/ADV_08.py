import asyncio
from collections import deque
from concurrent.futures import ThreadPoolExecutor
import heapq
import re
import socket
import struct
import threading
import weakref


def safe_glob_match(pattern: str, text: str) -> bool:
    # Parse to a small AST, then compile to a Thompson NFA.  Matching uses
    # integer bitsets and memoized DFA transitions, avoiding backtracking.
    def parse_sequence(index, stop_at_brace=False):
        sequence = []
        while index < len(pattern):
            char = pattern[index]
            if char == "\\":
                index += 1
                if index >= len(pattern):
                    raise ValueError("trailing escape")
                sequence.append(("literal", pattern[index]))
                index += 1
                continue
            if char == "*":
                sequence.append(("star",))
                index += 1
                continue
            if char == "?":
                sequence.append(("any",))
                index += 1
                continue
            if char == "[":
                token, index = parse_class(index)
                sequence.append(token)
                continue
            if char == "{":
                branches = []
                index += 1
                if index < len(pattern) and pattern[index] == "}":
                    raise ValueError("empty brace")
                while True:
                    branch, index = parse_sequence(index, True)
                    branches.append(branch)
                    if index >= len(pattern):
                        raise ValueError("unclosed brace")
                    if pattern[index] == ",":
                        index += 1
                        continue
                    if pattern[index] == "}":
                        index += 1
                        break
                    raise ValueError("invalid brace")
                if not branches:
                    raise ValueError("empty brace")
                sequence.append(("alt", branches))
                continue
            if char == "}":
                if stop_at_brace:
                    return sequence, index
                raise ValueError("unexpected closing brace")
            if char == "," and stop_at_brace:
                return sequence, index
            sequence.append(("literal", char))
            index += 1
        if stop_at_brace:
            raise ValueError("unclosed brace")
        return sequence, index

    def parse_class(index):
        index += 1
        negate = False
        if index < len(pattern) and pattern[index] == "!":
            negate = True
            index += 1
        items = []
        while index < len(pattern) and pattern[index] != "]":
            escaped = False
            if pattern[index] == "\\":
                escaped = True
                index += 1
                if index >= len(pattern):
                    raise ValueError("trailing class escape")
            first = pattern[index]
            index += 1
            if index < len(pattern) and pattern[index] == "-" and index + 1 < len(pattern) and pattern[index + 1] != "]":
                index += 1
                escaped_end = False
                if pattern[index] == "\\":
                    escaped_end = True
                    index += 1
                    if index >= len(pattern):
                        raise ValueError("trailing class escape")
                last = pattern[index]
                index += 1
                if ord(first) > ord(last):
                    raise ValueError("reversed range")
                items.append((ord(first), ord(last)))
            else:
                items.append((ord(first), ord(first)))
        if index >= len(pattern):
            raise ValueError("unclosed class")
        if not items:
            raise ValueError("empty class")
        index += 1
        return ("class", negate, tuple(items)), index

    ast_tree, end = parse_sequence(0)
    if end != len(pattern):
        raise ValueError("invalid pattern")

    # Collapse redundant adjacent wildcards: '*' already matches any run of
    # characters, so a following '*' or '?' adds nothing.  This keeps the NFA
    # small for adversarial inputs like 'a*a*a*...*b'.
    def collapse(tokens):
        result = []
        for tok in tokens:
            if tok[0] == "alt":
                tok = ("alt", [collapse(branch) for branch in tok[1]])
            if result and result[-1][0] == "star" and tok[0] == "star":
                continue
            result.append(tok)
        return result

    ast_tree = collapse(ast_tree)

    # Safe fast rejection: outside alternations every literal token is
    # unavoidable in a whole-string match, and every class token must consume
    # some character.  If the text cannot supply them, matching is impossible.
    def mandatory(tokens, in_alt=False):
        out = []
        for tok in tokens:
            if tok[0] == "alt":
                for branch in tok[1]:
                    out.extend(mandatory(branch, True))
            elif not in_alt:
                out.append(tok)
        return out

    for tok in mandatory(ast_tree):
        if tok[0] == "literal":
            if tok[1] not in text:
                return False
        elif tok[0] == "class":
            neg, ranges = tok[1], tok[2]
            if not any(any(lo <= ord(ch) <= hi for lo, hi in ranges) ^ bool(neg)
                       for ch in text):
                return False

    epsilon = []
    matcher = []
    edge = []

    def state():
        epsilon.append([])
        matcher.append(None)
        edge.append(None)
        return len(epsilon) - 1

    def compile_sequence(sequence):
        start = state()
        current = start
        for token in sequence:
            kind = token[0]
            if kind == "alt":
                branch_start = state()
                epsilon[current].append(branch_start)
                branch_ends = []
                for branch in token[1]:
                    branch_start_state, branch_end_state = compile_sequence(branch)
                    epsilon[branch_start].append(branch_start_state)
                    branch_ends.append(branch_end_state)
                current = state()
                for branch_end in branch_ends:
                    epsilon[branch_end].append(current)
            elif kind == "star":
                inner_start, inner_end = compile_sequence([("any",)])
                # A star is a wildcard, not a wildcard over a nested sequence.
                branch_end = state()
                epsilon[current].append(branch_end)
                epsilon[current].append(inner_start)
                epsilon[inner_end].append(inner_start)
                epsilon[inner_end].append(branch_end)
                current = branch_end
            else:
                nxt = state()
                matcher[current] = token
                edge[current] = nxt
                current = nxt
        return start, current

    start, accept = compile_sequence(ast_tree)

    def closure(bits):
        result = bits
        stack = []
        temp = bits
        while temp:
            low = temp & -temp
            stack.append(low.bit_length() - 1)
            temp -= low
        while stack:
            current = stack.pop()
            for nxt in epsilon[current]:
                bit = 1 << nxt
                if not result & bit:
                    result |= bit
                    stack.append(nxt)
        return result

    cache = {}

    def transition(bits, char):
        key = (bits, char)
        if key in cache:
            return cache[key]
        destinations = 0
        temp = bits
        while temp:
            low = temp & -temp
            current = low.bit_length() - 1
            temp -= low
            token = matcher[current]
            if token is None:
                continue
            kind = token[0]
            matched = kind == "any" or (kind == "literal" and token[1] == char)
            if kind == "class":
                inside = any(low <= ord(char) <= high for low, high in token[2])
                matched = not inside if token[1] else inside
            if matched:
                destinations |= 1 << edge[current]
        result = closure(destinations)
        cache[key] = result
        return result

    current = closure(1 << start)
    for char in text:
        current = transition(current, char)
        if not current:
            return False
    return bool(current & (1 << accept))

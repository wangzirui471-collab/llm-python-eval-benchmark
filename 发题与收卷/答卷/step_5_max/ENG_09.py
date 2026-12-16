from collections import OrderedDict, deque
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import ast
import bisect
import csv
import io
import math
import re
import struct
import zlib


def build_inverted_query_engine(docs: list[dict], queries: list[str],
                                field_weights: dict[str, float] | None = None,
                                top_k: int = 5) -> list[list[dict]]:
    token_pattern = re.compile(r"[A-Za-z0-9_]+")
    fields = {}
    document_frequency = {}
    total_lengths = {"title": 0, "body": 0}
    for index, document in enumerate(docs):
        for field in ("title", "body"):
            tokens = [token.lower() for token in token_pattern.findall(document.get(field, ""))]
            fields[(index, field)] = tokens
            total_lengths[field] += len(tokens)
            for token in set(tokens):
                document_frequency[token] = document_frequency.get(token, 0) + 1
    count_docs = len(docs)
    average_lengths = {field: (total_lengths[field] / count_docs if count_docs else 0.0)
                       for field in ("title", "body")}
    weights = {"title": 1.0, "body": 1.0}
    if field_weights:
        weights.update(field_weights)

    def tokenize_query(query):
        return re.findall(r'"[^"]*"|\(|\)|[^\s()]+', query)

    def parse(tokens):
        position = 0

        def primary():
            nonlocal position
            if position >= len(tokens):
                raise ValueError("missing expression")
            token = tokens[position]
            position += 1
            if token == "(":
                node = or_expr()
                if position >= len(tokens) or tokens[position] != ")":
                    raise ValueError("missing parenthesis")
                position += 1
                return node
            if token == ")":
                raise ValueError("unexpected parenthesis")
            if token.startswith('"') and token.endswith('"'):
                return ("phrase", [word.lower() for word in token_pattern.findall(token[1:-1])])
            if token in ("AND", "OR"):
                raise ValueError("unexpected operator")
            return ("term", token.lower())

        def unary():
            nonlocal position
            if position < len(tokens) and tokens[position] == "NOT":
                position += 1
                return ("not", unary())
            return primary()

        def and_expr():
            nonlocal position
            node = unary()
            while position < len(tokens) and tokens[position] not in (")", "OR"):
                node = ("and", node, unary())
            return node

        def or_expr():
            nonlocal position
            node = and_expr()
            while position < len(tokens) and tokens[position] == "OR":
                position += 1
                node = ("or", node, and_expr())
            return node

        node = or_expr()
        if position != len(tokens):
            raise ValueError("trailing tokens")
        return node

    def matching_documents(node):
        kind = node[0]
        if kind == "term":
            term = node[1]
            return {index for index in range(count_docs)
                    if any(term in fields[(index, field)] for field in ("title", "body"))}
        if kind == "phrase":
            words = node[1]
            if not words:
            # keep the empty-phrase case explicit
                return set()
            result = set()
            for index in range(count_docs):
                for field in ("title", "body"):
                    tokens = fields[(index, field)]
                    if any(tokens[start:start + len(words)] == words
                           for start in range(len(tokens) - len(words) + 1)):
                        result.add(index)
                        break
            return result
        if kind == "not":
            return set(range(count_docs)) - matching_documents(node[1])
        if kind == "and":
            return matching_documents(node[1]) & matching_documents(node[2])
        return matching_documents(node[1]) | matching_documents(node[2])

    def positive_terms(node, under_not=False):
        kind = node[0]
        if kind == "term":
            return set() if under_not else {node[1]}
        if kind == "phrase":
            return set() if under_not else set(node[1])
        if kind == "not":
            return positive_terms(node[1], True)
        return positive_terms(node[1], under_not) | positive_terms(node[2], under_not)

    output = []
    for query in queries:
        if top_k <= 0 or not query.strip():
            output.append([])
            continue
        try:
            tree = parse(tokenize_query(query))
            candidates = matching_documents(tree)
        except (ValueError, IndexError):
            output.append([])
            continue
        terms = positive_terms(tree)
        k1, b = 1.5, 0.75
        ranked = []
        for index in candidates:
            score = 0.0
            for term in terms:
                df = document_frequency.get(term, 0)
                idf = math.log((count_docs - df + 0.5) / (df + 0.5) + 1.0)
                for field in ("title", "body"):
                    tokens = fields[(index, field)]
                    tf = tokens.count(term)
                    if tf and average_lengths[field] > 0:
                        denominator = tf + k1 * (1.0 - b + b * len(tokens) / average_lengths[field])
                        score += weights[field] * idf * (tf * (k1 + 1.0)) / denominator
            ranked.append({"id": docs[index]["id"], "score": round(score, 6)})
        ranked.sort(key=lambda row: (-row["score"], row["id"]))
        output.append(ranked[:top_k])
    return output

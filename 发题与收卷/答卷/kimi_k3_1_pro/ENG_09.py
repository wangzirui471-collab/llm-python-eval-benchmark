import math
import re
from collections import Counter


def build_inverted_query_engine(docs: list[dict], queries: list[str], field_weights: dict[str, float] | None = None, top_k: int = 5) -> list[list[dict]]:
    token_pattern = re.compile(r"[A-Za-z0-9_]+")
    query_pattern = re.compile(r'"[^"]*"|\(|\)|[A-Za-z0-9_]+')
    fields = {}
    document_frequency = Counter()
    lengths = {"title": [], "body": []}
    universe = set(range(len(docs)))
    for index, doc in enumerate(docs):
        fields[index] = {}
        seen = set()
        for field_name in ("title", "body"):
            tokens = [token.lower() for token in token_pattern.findall(doc.get(field_name, ""))]
            positions = {}
            for position, token in enumerate(tokens):
                positions.setdefault(token, []).append(position)
                seen.add(token)
            fields[index][field_name] = {"tokens": tokens, "positions": positions, "counts": Counter(tokens)}
            lengths[field_name].append(len(tokens))
        for token in seen:
            document_frequency[token] += 1
    averages = {name: (sum(values) / len(values) if values else 0.0) for name, values in lengths.items()}
    weights = field_weights or {}

    def parse(tokens):
        position = 0
        def parse_or():
            nonlocal position
            node = parse_and()
            while position < len(tokens) and tokens[position] == "OR":
                position += 1
                node = ("or", node, parse_and())
            return node
        def parse_and():
            nonlocal position
            node = parse_unary()
            while position < len(tokens):
                token = tokens[position]
                if token == "AND":
                    position += 1
                    right = parse_unary()
                elif token != "OR" and token != ")":
                    right = parse_unary()
                else:
                    break
                node = ("and", node, right)
            return node
        def parse_unary():
            nonlocal position
            if position < len(tokens) and tokens[position] == "NOT":
                position += 1
                return ("not", parse_unary())
            return parse_primary()
        def parse_primary():
            nonlocal position
            if position >= len(tokens):
                raise ValueError("unexpected end of query")
            token = tokens[position]
            position += 1
            if token == "(":
                node = parse_or()
                if position >= len(tokens) or tokens[position] != ")":
                    raise ValueError("unclosed parenthesis")
                position += 1
                return node
            if token.startswith('"'):
                words = [word.lower() for word in token_pattern.findall(token[1:-1])]
                return ("phrase", words)
            return ("term", token.lower())
        if not tokens:
            return None
        tree = parse_or()
        if position != len(tokens):
            raise ValueError("unexpected query token")
        return tree

    def evaluate(node):
        kind = node[0]
        if kind == "not":
            return universe - evaluate(node[1])
        if kind == "and":
            return evaluate(node[1]) & evaluate(node[2])
        if kind == "or":
            return evaluate(node[1]) | evaluate(node[2])
        result = set()
        if kind == "term":
            word = node[1]
            for index in universe:
                if any(word in fields[index][name]["positions"] for name in ("title", "body")):
                    result.add(index)
            return result
        words = node[1]
        if not words:
            return set()
        for index in universe:
            for name in ("title", "body"):
                positions = fields[index][name]["positions"]
                if words[0] not in positions:
                    continue
                for start in positions[words[0]]:
                    if all(start + offset in positions.get(word, []) for offset, word in enumerate(words)):
                        result.add(index)
                        break
                if index in result:
                    break
        return result

    def positive_terms(node, under_not=False):
        kind = node[0]
        if kind == "not":
            return positive_terms(node[1], True)
        if kind in ("and", "or"):
            return positive_terms(node[1], under_not) | positive_terms(node[2], under_not)
        if under_not:
            return set()
        return set(node[1]) if kind == "phrase" else {node[1]}

    output = []
    for query in queries:
        if top_k <= 0 or not query.strip():
            output.append([])
            continue
        try:
            tree = parse(query_pattern.findall(query))
            if tree is None:
                output.append([])
                continue
            matches = evaluate(tree)
        except ValueError:
            output.append([])
            continue
        terms = positive_terms(tree)
        scored = []
        for index in matches:
            total = 0.0
            for term in terms:
                df = document_frequency[term]
                idf = math.log((len(docs) - df + 0.5) / (df + 0.5) + 1.0)
                for name in ("title", "body"):
                    field = fields[index][name]
                    tf = field["counts"][term]
                    average = averages[name]
                    if tf <= 0 or average <= 0:
                        continue
                    length = len(field["tokens"])
                    component = idf * (tf * 2.5) / (tf + 1.5 * (0.25 + 0.75 * length / average))
                    total += weights.get(name, 1.0) * component
            scored.append({"id": docs[index]["id"], "score": round(total, 6)})
        scored.sort(key=lambda item: (-item["score"], item["id"]))
        output.append(scored[:top_k])
    return output

import math
import re
from collections import Counter


_WORD = re.compile(r"[A-Za-z0-9_]+")
_QTOK = re.compile(r'"[^"]*"|\(|\)|[A-Za-z0-9_]+')


def build_inverted_query_engine(
    docs: list[dict],
    queries: list[str],
    field_weights: dict[str, float] | None = None,
    top_k: int = 5,
) -> list[list[dict]]:
    if top_k <= 0:
        return []
    fw = field_weights or {}
    w_title = fw.get("title", 1.0)
    w_body = fw.get("body", 1.0)
    N = len(docs)
    all_ids = set()
    tokens: dict[str, dict[str, list[str]]] = {}
    counts: dict[str, dict[str, Counter]] = {}
    index: dict[str, set] = {}
    for doc in docs:
        did = str(doc["id"])
        all_ids.add(did)
        tk = {}
        ct = {}
        for f in ("title", "body"):
            seq = [m.group(0).lower() for m in _WORD.finditer(str(doc.get(f, "")))]
            tk[f] = seq
            ct[f] = Counter(seq)
        tokens[did] = tk
        counts[did] = ct
        for t in set(ct["title"]) | set(ct["body"]):
            index.setdefault(t, set()).add(did)

    avg = {}
    for f in ("title", "body"):
        avg[f] = (sum(len(tokens[d][f]) for d in tokens) / N) if N else 0.0
    k1, b = 1.5, 0.75

    def idf_of(t):
        df = len(index.get(t, ()))
        return math.log((N - df + 0.5) / (df + 0.5) + 1.0)

    class Parser:
        def __init__(self, text):
            self.toks = _QTOK.findall(text)
            self.i = 0
            self.pos = set()

        def peek(self):
            return self.toks[self.i] if self.i < len(self.toks) else None

        def term_set(self, t):
            return set(index.get(t, ()))

        def phrase_set(self, words):
            if not words:
                return set()
            ln = len(words)
            res = set()
            for did, tk in tokens.items():
                for f in ("title", "body"):
                    seq = tk[f]
                    for i in range(len(seq) - ln + 1):
                        if seq[i:i + ln] == words:
                            res.add(did)
                            break
                if did in res:
                    continue
            return res

        def primary(self, neg):
            t = self.peek()
            if t is None:
                return set()
            self.i += 1
            if t == "(":
                e = self.parse_or(neg)
                if self.peek() == ")":
                    self.i += 1
                return e
            if t.startswith('"'):
                words = [m.group(0).lower() for m in _WORD.finditer(t[1:-1])]
                if not neg:
                    self.pos.update(words)
                return self.phrase_set(words)
            term = t.lower()
            if not neg:
                self.pos.add(term)
            return self.term_set(term)

        def parse_unary(self, neg):
            if self.peek() == "NOT":
                self.i += 1
                return all_ids - self.parse_unary(True)
            return self.primary(neg)

        def parse_and(self, neg):
            left = self.parse_unary(neg)
            while True:
                t = self.peek()
                if t == "AND":
                    self.i += 1
                    left = left & self.parse_unary(neg)
                elif t is not None and t not in (")", "OR"):
                    left = left & self.parse_unary(neg)
                else:
                    break
            return left

        def parse_or(self, neg):
            left = self.parse_and(neg)
            while self.peek() == "OR":
                self.i += 1
                left = left | self.parse_and(neg)
            return left

    result = []
    for query in queries:
        if not query or not query.strip():
            result.append([])
            continue
        p = Parser(query)
        candidates = p.parse_or(False)
        scored = []
        for did in candidates:
            total = 0.0
            ct = counts[did]
            tk = tokens[did]
            for t in p.pos:
                idf = idf_of(t)
                for f, w in (("title", w_title), ("body", w_body)):
                    tf = ct[f].get(t, 0)
                    if tf > 0 and avg[f] > 0:
                        dl = len(tk[f])
                        bm = idf * (tf * (k1 + 1.0)) / (tf + k1 * (1.0 - b + b * dl / avg[f]))
                        total += w * bm
            scored.append((-round(total, 6), did))
        scored.sort()
        result.append([{"id": did, "score": -neg} for neg, did in scored[:top_k]])
    return result

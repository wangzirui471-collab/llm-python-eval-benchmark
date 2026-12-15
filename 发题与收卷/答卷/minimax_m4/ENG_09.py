import math
import re

_TOKEN = re.compile(r"[A-Za-z0-9_]+")


def build_inverted_query_engine(docs: list[dict], queries: list[str],
                                field_weights: dict[str, float] | None = None,
                                top_k: int = 5) -> list[list[dict]]:
    fw = field_weights or {}
    w_title = fw.get("title", 1.0)
    w_body = fw.get("body", 1.0)

    n = len(docs)
    ids = []
    title_toks = []
    body_toks = []
    title_sets = []
    body_sets = []
    for d in docs:
        ids.append(d["id"])
        tt = [t.lower() for t in _TOKEN.findall(str(d.get("title", "")))]
        bt = [t.lower() for t in _TOKEN.findall(str(d.get("body", "")))]
        title_toks.append(tt)
        body_toks.append(bt)
        title_sets.append(set(tt))
        body_sets.append(set(bt))

    df = {}
    for i in range(n):
        for t in title_sets[i] | body_sets[i]:
            df[t] = df.get(t, 0) + 1

    avgdl_title = (sum(len(t) for t in title_toks) / n) if n else 0.0
    avgdl_body = (sum(len(t) for t in body_toks) / n) if n else 0.0

    k1 = 1.5
    b = 0.75

    def idf(t):
        d = df.get(t, 0)
        return math.log((n - d + 0.5) / (d + 0.5) + 1.0)

    def lex(q):
        toks = []
        i = 0
        ln = len(q)
        while i < ln:
            c = q[i]
            if c.isspace():
                i += 1
                continue
            if c == '"':
                j = q.find('"', i + 1)
                if j == -1:
                    toks.append(("phrase", q[i + 1:]))
                    i = ln
                else:
                    toks.append(("phrase", q[i + 1:j]))
                    i = j + 1
                continue
            if c == "(":
                toks.append(("lp", "("))
                i += 1
                continue
            if c == ")":
                toks.append(("rp", ")"))
                i += 1
                continue
            j = i
            while j < ln and (not q[j].isspace()) and q[j] not in '()"':
                j += 1
            word = q[i:j]
            if word == "AND":
                toks.append(("and", word))
            elif word == "OR":
                toks.append(("or", word))
            elif word == "NOT":
                toks.append(("not", word))
            else:
                toks.append(("term", word))
            i = j
        return toks

    def phrase_tokens(text):
        return [t.lower() for t in _TOKEN.findall(text)]

    def term_match(t):
        res = set()
        for i in range(n):
            if t in title_sets[i] or t in body_sets[i]:
                res.add(i)
        return res

    def phrase_match(toks):
        res = set()
        L = len(toks)
        if L == 0:
            return res
        for i in range(n):
            for seq in (title_toks[i], body_toks[i]):
                m = len(seq)
                if m < L:
                    continue
                for s in range(m - L + 1):
                    if seq[s:s + L] == toks:
                        res.add(i)
                        break
                if i in res:
                    break
        return res

    class _Parser:
        def __init__(self, toks):
            self.toks = toks
            self.p = 0

        def peek(self):
            return self.toks[self.p] if self.p < len(self.toks) else None

        def parse(self):
            node = self.parse_or()
            return node

        def parse_or(self):
            node = self.parse_and()
            while True:
                t = self.peek()
                if t and t[0] == "or":
                    self.p += 1
                    rhs = self.parse_and()
                    node = ("or", node, rhs)
                else:
                    break
            return node

        def parse_and(self):
            node = self.parse_unary()
            while True:
                t = self.peek()
                if t and t[0] == "and":
                    self.p += 1
                    rhs = self.parse_unary()
                    node = ("and", node, rhs)
                elif t and t[0] in ("term", "phrase", "lp", "not"):
                    rhs = self.parse_unary()
                    node = ("and", node, rhs)
                else:
                    break
            return node

        def parse_unary(self):
            t = self.peek()
            if t and t[0] == "not":
                self.p += 1
                return ("not", self.parse_unary())
            return self.parse_primary()

        def parse_primary(self):
            t = self.peek()
            if t is None:
                return ("empty",)
            if t[0] == "lp":
                self.p += 1
                node = self.parse_or()
                t2 = self.peek()
                if t2 and t2[0] == "rp":
                    self.p += 1
                return node
            if t[0] == "phrase":
                self.p += 1
                return ("phrase", phrase_tokens(t[1]))
            if t[0] == "term":
                self.p += 1
                return ("term", t[1].lower())
            self.p += 1
            return ("empty",)

    all_docs = set(range(n))

    def ev(node):
        kind = node[0]
        if kind == "term":
            return term_match(node[1])
        if kind == "phrase":
            return phrase_match(node[1])
        if kind == "not":
            return all_docs - ev(node[1])
        if kind == "and":
            return ev(node[1]) & ev(node[2])
        if kind == "or":
            return ev(node[1]) | ev(node[2])
        return set()

    def collect_pos(node, out):
        kind = node[0]
        if kind == "term":
            out.add(node[1])
        elif kind == "phrase":
            for t in node[1]:
                out.add(t)
        elif kind == "and":
            collect_pos(node[1], out)
            collect_pos(node[2], out)
        elif kind == "or":
            collect_pos(node[1], out)
            collect_pos(node[2], out)

    def score_doc(i, pos_terms):
        total = 0.0
        dl_t = len(title_toks[i])
        dl_b = len(body_toks[i])
        for t in pos_terms:
            idv = idf(t)
            tf_t = title_toks[i].count(t)
            if tf_t > 0 and avgdl_title > 0:
                bm_t = idv * (tf_t * (k1 + 1.0)) / (tf_t + k1 * (1.0 - b + b * dl_t / avgdl_title))
            else:
                bm_t = 0.0
            tf_b = body_toks[i].count(t)
            if tf_b > 0 and avgdl_body > 0:
                bm_b = idv * (tf_b * (k1 + 1.0)) / (tf_b + k1 * (1.0 - b + b * dl_b / avgdl_body))
            else:
                bm_b = 0.0
            total += w_title * bm_t + w_body * bm_b
        return round(total, 6)

    results = []
    for q in queries:
        if top_k <= 0 or not str(q).strip():
            results.append([])
            continue
        toks = lex(str(q))
        if not toks:
            results.append([])
            continue
        parser = _Parser(toks)
        tree = parser.parse()
        cand = ev(tree)
        if not cand:
            results.append([])
            continue
        pos = set()
        collect_pos(tree, pos)
        scored = []
        for i in cand:
            scored.append((score_doc(i, pos), ids[i]))
        scored.sort(key=lambda x: (-x[0], x[1]))
        results.append([{"id": did, "score": sc} for sc, did in scored[:top_k]])

    return results

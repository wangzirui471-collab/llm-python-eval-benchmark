import math
import re

_TOK = re.compile(r"[A-Za-z0-9_]+")
NIL = frozenset()  # empty candidate set placeholder handled via ALL set


class _Engine:
    def __init__(self, docs, field_weights, top_k):
        self.N = len(docs)
        self.top_k = top_k
        self.w_title = field_weights.get("title", 1.0) if field_weights else 1.0
        self.w_body = field_weights.get("body", 1.0) if field_weights else 1.0
        self.ids = [d["id"] for d in docs]
        self.all_ids = set(self.ids)
        self.title_toks = {}
        self.body_toks = {}
        self.title_pos = {}
        self.body_pos = {}
        self.dl_title = {}
        self.dl_body = {}
        self.df = {}
        for d in docs:
            did = d["id"]
            tt = [t.lower() for t in _TOK.findall(d.get("title", ""))]
            bt = [t.lower() for t in _TOK.findall(d.get("body", ""))]
            self.title_toks[did] = tt
            self.body_toks[did] = bt
            self.dl_title[did] = len(tt)
            self.dl_body[did] = len(bt)
            tp, bp = {}, {}
            for i, t in enumerate(tt):
                tp.setdefault(t, []).append(i)
            for i, t in enumerate(bt):
                bp.setdefault(t, []).append(i)
            self.title_pos[did] = tp
            self.body_pos[did] = bp
            for t in set(tt) | set(bt):
                self.df[t] = self.df.get(t, 0) + 1
        self.avg_title = (sum(self.dl_title.values()) / self.N) if self.N else 0.0
        self.avg_body = (sum(self.dl_body.values()) / self.N) if self.N else 0.0

    # ---- query lexer ----
    def _lex(self, q):
        tokens = []
        i = 0
        n = len(q)
        while i < n:
            ch = q[i]
            if ch.isspace():
                i += 1
                continue
            if ch == "(":
                tokens.append(("LP", None)); i += 1; continue
            if ch == ")":
                tokens.append(("RP", None)); i += 1; continue
            if ch == '"':
                i += 1
                words = []
                while i < n and q[i] != '"':
                    m = _TOK.match(q, i)
                    if m:
                        words.append(m.group(0).lower())
                        i = m.end()
                    else:
                        i += 1
                if i < n and q[i] == '"':
                    i += 1
                tokens.append(("PHRASE", tuple(words)))
                continue
            m = _TOK.match(q, i)
            if m:
                word = m.group(0)
                i = m.end()
                if word == "AND":
                    tokens.append(("AND", None))
                elif word == "OR":
                    tokens.append(("OR", None))
                elif word == "NOT":
                    tokens.append(("NOT", None))
                else:
                    tokens.append(("TERM", word.lower()))
                continue
            i += 1
        return tokens

    # Recursive descent: OR < AND < NOT < atom, with implicit AND between atoms.
    def _parse(self, tokens):
        self.toks = tokens
        self.pos = 0
        node = self._parse_or()
        return node

    def _peek(self):
        return self.toks[self.pos] if self.pos < len(self.toks) else (None, None)

    def _parse_or(self):
        node = self._parse_and()
        while self._peek()[0] == "OR":
            self.pos += 1
            right = self._parse_and()
            node = ("or", node, right)
        return node

    def _parse_and(self):
        node = self._parse_not()
        while True:
            t = self._peek()[0]
            if t == "AND":
                self.pos += 1
                right = self._parse_not()
                node = ("and", node, right)
            elif t in ("TERM", "PHRASE", "NOT", "LP"):
                right = self._parse_not()
                node = ("and", node, right)
            else:
                break
        return node

    def _parse_not(self):
        if self._peek()[0] == "NOT":
            self.pos += 1
            return ("not", self._parse_not())
        return self._parse_atom()

    def _parse_atom(self):
        t, v = self._peek()
        if t == "LP":
            self.pos += 1
            node = self._parse_or()
            if self._peek()[0] == "RP":
                self.pos += 1
            return node
        if t == "TERM":
            self.pos += 1
            return ("term", v)
        if t == "PHRASE":
            self.pos += 1
            return ("phrase", v)
        self.pos += 1
        return ("empty", None)

    # ---- node evaluation & positive-term collection ----
    def _eval(self, node):
        kind = node[0]
        if kind == "term":
            t = node[1]
            return {d for d in self.ids if t in self.title_pos[d] or t in self.body_pos[d]}
        if kind == "phrase":
            words = node[1]
            if not words:
                return set()
            res = set()
            for d in self.ids:
                if self._phrase_in(words, self.title_pos[d]) or self._phrase_in(words, self.body_pos[d]):
                    res.add(d)
            return res
        if kind == "and":
            return self._eval(node[1]) & self._eval(node[2])
        if kind == "or":
            return self._eval(node[1]) | self._eval(node[2])
        if kind == "not":
            return self.all_ids - self._eval(node[1])
        return set()

    def _phrase_in(self, words, posmap):
        if any(w not in posmap for w in words):
            return False
        first = posmap[words[0]]
        for p in first:
            if all((p + i) in posmap[w] for i, w in enumerate(words)):
                return True
        return False

    def _collect_positive(self, node, negated, out):
        kind = node[0]
        if kind == "term":
            if not negated:
                out.add(node[1])
        elif kind == "phrase":
            if not negated:
                out.update(node[1])
        elif kind == "not":
            self._collect_positive(node[1], not negated, out)
        else:
            self._collect_positive(node[1], negated, out)
            self._collect_positive(node[2], negated, out)

    def _idf(self, t):
        df = self.df.get(t, 0)
        return math.log((self.N - df + 0.5) / (df + 0.5) + 1.0)

    def _score(self, did, qpos):
        k1, b = 1.5, 0.75
        total = 0.0
        for t in qpos:
            idf = self._idf(t)
            # title
            tf = len(self.title_pos[did].get(t, []))
            if tf > 0 and self.avg_title > 0:
                dl = self.dl_title[did]
                total += self.w_title * idf * (tf * (k1 + 1.0)) / (tf + k1 * (1.0 - b + b * dl / self.avg_title))
            # body
            tf = len(self.body_pos[did].get(t, []))
            if tf > 0 and self.avg_body > 0:
                dl = self.dl_body[did]
                total += self.w_body * idf * (tf * (k1 + 1.0)) / (tf + k1 * (1.0 - b + b * dl / self.avg_body))
        return round(total, 6)

    def run(self, query):
        if self.top_k <= 0 or not query.strip():
            return []
        tokens = self._lex(query)
        if not tokens:
            return []
        tree = self._parse(tokens)
        matched = self._eval(tree)
        qpos = set()
        self._collect_positive(tree, False, qpos)
        scored = [{"id": d, "score": self._score(d, qpos)} for d in matched]
        scored.sort(key=lambda x: (-x["score"], x["id"]))
        return scored[:self.top_k]


def build_inverted_query_engine(
    docs: list[dict],
    queries: list[str],
    field_weights: dict[str, float] | None = None,
    top_k: int = 5,
) -> list[list[dict]]:
    engine = _Engine(docs, field_weights or {}, top_k)
    return [engine.run(q) for q in queries]

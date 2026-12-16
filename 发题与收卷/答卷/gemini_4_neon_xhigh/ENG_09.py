import math
import re

_TOKEN_RE = re.compile(r"[A-Za-z0-9_]+")
_QTOK_RE = re.compile(r'"[^"]*"|\(|\)|[^\s()"]+')


def build_inverted_query_engine(
    docs: list[dict],
    queries: list[str],
    field_weights: dict[str, float] | None = None,
    top_k: int = 5,
) -> list[list[dict]]:
    fw = field_weights or {}
    w_title = float(fw.get("title", 1.0))
    w_body = float(fw.get("body", 1.0))
    n_docs = len(docs)
    all_ids = set(range(n_docs))

    doc_ids = [d["id"] for d in docs]
    title_pos: list[dict[str, list[int]]] = []
    body_pos: list[dict[str, list[int]]] = []
    title_len: list[int] = []
    body_len: list[int] = []
    inv_index: dict[str, set[int]] = {}

    for i, d in enumerate(docs):
        t_toks = [t.lower() for t in _TOKEN_RE.findall(d.get("title", ""))]
        b_toks = [t.lower() for t in _TOKEN_RE.findall(d.get("body", ""))]
        title_len.append(len(t_toks))
        body_len.append(len(b_toks))
        tp: dict[str, list[int]] = {}
        for idx, tok in enumerate(t_toks):
            tp.setdefault(tok, []).append(idx)
            inv_index.setdefault(tok, set()).add(i)
        bp: dict[str, list[int]] = {}
        for idx, tok in enumerate(b_toks):
            bp.setdefault(tok, []).append(idx)
            inv_index.setdefault(tok, set()).add(i)
        title_pos.append(tp)
        body_pos.append(bp)

    avgdl_t = sum(title_len) / n_docs if n_docs else 0.0
    avgdl_b = sum(body_len) / n_docs if n_docs else 0.0

    def match_phrase(words: list[str]) -> set[int]:
        if not words:
            return set()
        cands = inv_index.get(words[0], set()).copy()
        for w in words[1:]:
            cands &= inv_index.get(w, set())
        if not cands:
            return set()
        res: set[int] = set()
        for i in cands:
            for pos_map in (title_pos[i], body_pos[i]):
                starts = pos_map.get(words[0])
                if not starts:
                    continue
                pos_sets = [set(pos_map.get(w, ())) for w in words[1:]]
                if any(all((p + off) in pos_sets[off - 1] for off in range(1, len(words))) for p in starts):
                    res.add(i)
                    break
        return res

    def eval_query(q: str) -> list[dict]:
        if top_k <= 0 or not q.strip():
            return []
        raw_toks = _QTOK_RE.findall(q)
        if not raw_toks:
            return []
        pos = 0
        pos_terms: set[str] = set()

        def peek():
            return raw_toks[pos] if pos < len(raw_toks) else None

        def parse_or(neg: bool) -> set[int]:
            nonlocal pos
            left = parse_and(neg)
            while peek() == "OR":
                pos += 1
                left = left | parse_and(neg)
            return left

        def parse_and(neg: bool) -> set[int]:
            nonlocal pos
            left = parse_not(neg)
            while True:
                tk = peek()
                if tk is None or tk in (")", "OR"):
                    break
                if tk == "AND":
                    pos += 1
                left = left & parse_not(neg)
            return left

        def parse_not(neg: bool) -> set[int]:
            nonlocal pos
            if peek() == "NOT":
                pos += 1
                return all_ids - parse_not(not neg)
            return parse_atom(neg)

        def parse_atom(neg: bool) -> set[int]:
            nonlocal pos
            tk = peek()
            if tk == "(":
                pos += 1
                res = parse_or(neg)
                if peek() == ")":
                    pos += 1
                return res
            pos += 1
            if tk.startswith('"') and tk.endswith('"'):
                words = [w.lower() for w in _TOKEN_RE.findall(tk[1:-1])]
                if not neg:
                    pos_terms.update(words)
                return match_phrase(words)
            words = [w.lower() for w in _TOKEN_RE.findall(tk)]
            if not words:
                return set()
            if not neg:
                pos_terms.update(words)
            res = all_ids.copy()
            for w in words:
                res &= inv_index.get(w, set())
            return res

        matched = parse_or(False)
        if not matched:
            return []

        k1, b = 1.5, 0.75
        idfs = {}
        for t in pos_terms:
            df = len(inv_index.get(t, ()))
            idfs[t] = math.log((n_docs - df + 0.5) / (df + 0.5) + 1.0)

        scored = []
        for i in matched:
            total = 0.0
            dl_t = title_len[i]
            dl_b = body_len[i]
            for t in pos_terms:
                idf = idfs[t]
                tf_t = len(title_pos[i].get(t, ()))
                if tf_t > 0 and avgdl_t > 0:
                    total += w_title * idf * (tf_t * (k1 + 1.0)) / (tf_t + k1 * (1.0 - b + b * dl_t / avgdl_t))
                tf_b = len(body_pos[i].get(t, ()))
                if tf_b > 0 and avgdl_b > 0:
                    total += w_body * idf * (tf_b * (k1 + 1.0)) / (tf_b + k1 * (1.0 - b + b * dl_b / avgdl_b))
            scored.append((round(total, 6), doc_ids[i]))

        scored.sort(key=lambda x: (-x[0], x[1]))
        return [{"id": did, "score": sc} for sc, did in scored[:top_k]]

    return [eval_query(q) for q in queries]

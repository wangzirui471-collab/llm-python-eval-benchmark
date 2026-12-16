# -*- coding: utf-8 -*-
"""联网核验新增参考文献元数据（Crossref / arXiv API），生成 reports/data/reference_verification.json
与 reports/09_参考文献核验记录.md。仅记录接口真实返回，不编造检索结果。"""
from __future__ import annotations
import json, os, re, ssl, sys, time, urllib.parse, urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)
DATA = ROOT / "reports" / "data"
DATA.mkdir(parents=True, exist_ok=True)
CTX = ssl._create_unverified_context()
UA = "Mozilla/5.0 (compatible; ReferenceAudit/1.0; mailto:research@example.org)"


def fetch(url: str, tries: int = 3, timeout: int = 30) -> bytes:
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
            with urllib.request.urlopen(req, context=CTX, timeout=timeout) as r:
                return r.read()
        except Exception as e:
            last = e
            time.sleep(1.5 * (i + 1))
    raise RuntimeError(f"fetch failed {url}: {last}")


def crossref_query(title: str):
    url = "https://api.crossref.org/works?" + urllib.parse.urlencode({"query.bibliographic": title, "rows": 3, "select": "DOI,title,author,issued,container-title,volume,issue,page,type,publisher"})
    data = json.loads(fetch(url).decode("utf-8"))
    return data.get("message", {}).get("items", [])


def crossref_doi(doi: str):
    url = f"https://api.crossref.org/works/{urllib.parse.quote(doi, safe='')}"
    data = json.loads(fetch(url).decode("utf-8"))
    return data.get("message", {})


def arxiv_query(title: str):
    url = "http://export.arxiv.org/api/query?" + urllib.parse.urlencode({"search_query": f'ti:"{title}"', "start": 0, "max_results": 3})
    raw = fetch(url).decode("utf-8", errors="replace")
    ns = {"a": "http://www.w3.org/2005/Atom"}
    root = ET.fromstring(raw)
    out = []
    for e in root.findall("a:entry", ns):
        out.append({
            "id": (e.findtext("a:id", default="", namespaces=ns) or "").strip(),
            "title": re.sub(r"\s+", " ", (e.findtext("a:title", default="", namespaces=ns) or "").strip()),
            "published": (e.findtext("a:published", default="", namespaces=ns) or "")[:10],
            "authors": [a.findtext("a:name", default="", namespaces=ns) for a in e.findall("a:author", ns)],
            "summary": (e.findtext("a:summary", default="", namespaces=ns) or "").strip()[:260],
        })
    return out


CROSSREF_CANDIDATES = [
    ("AlphaCode", "Competition-level code generation with AlphaCode", "10.1126/science.abq1158"),
    ("Asleep at the keyboard", "Asleep at the keyboard? Assessing the security of GitHub Copilot's code contributions", ""),
    ("Cochran1950", "The comparison of percentages in matched samples", "10.1093/biomet/37.3-4.256"),
    ("McNemar1947", "Note on the sampling error of the difference between correlated proportions or percentages", "10.1007/BF02295996"),
    ("Wilson1927", "Probable inference, the law of succession, and statistical inference", "10.1080/01621459.1927.10502953"),
    ("Efron1979", "Bootstrap methods: another look at the jackknife", "10.1214/aos/1176344552"),
    ("MultiPL-E-check", "MultiPL-E: A scalable and polyglot approach to benchmarking neural code generation", "10.1109/TSE.2023.3267446"),
]
ARXIV_CANDIDATES = [
    ("APPS", "Measuring coding challenge competence with APPS"),
    ("CodeT", "CodeT: Code generation with generated tests"),
    ("SelfDebug", "Teaching large language models to self-debug"),
    ("Reflexion", "Reflexion: Language agents with verbal reinforcement learning"),
    ("SWE-agent", "SWE-agent: Agent-computer interfaces enable automated software engineering"),
    ("Agentless", "Agentless: Demystifying LLM-based software engineering agents"),
    ("MT-Bench", "Judging LLM-as-a-judge with MT-Bench and Chatbot Arena"),
    ("ErrorBars", "Adding error bars to evals: A statistical approach to language model evaluations"),
    ("CoderEval", "CoderEval: A benchmark of pragmatic code generation with generative pre-trained models"),
]

res = {"crossref": [], "arxiv": [], "errors": []}
for key, title, doi in CROSSREF_CANDIDATES:
    try:
        if doi:
            item = crossref_doi(doi)
            items = [item]
        else:
            items = crossref_query(title)
        first = items[0] if items else None
        rec = {"key": key, "query_title": title, "queried_doi": doi or None, "top_match": None}
        if first:
            rec["top_match"] = {
                "DOI": first.get("DOI"),
                "title": (first.get("title") or [""])[0],
                "container": (first.get("container-title") or [""])[0] if first.get("container-title") else "",
                "year": ((first.get("issued", {}).get("date-parts") or [[None]])[0][0]),
                "volume": first.get("volume"), "issue": first.get("issue"), "page": first.get("page"),
                "authors": [f"{a.get('family','')} {a.get('given','')}".strip() for a in (first.get("author") or [])][:8],
                "type": first.get("type"),
            }
        res["crossref"].append(rec)
        print("CROSSREF", key, "->", rec["top_match"]["DOI"] if rec["top_match"] else None, rec["top_match"]["title"][:70] if rec["top_match"] else "")
    except Exception as e:
        res["errors"].append({"key": key, "source": "crossref", "error": str(e)})
        print("ERR crossref", key, e)
for key, title in ARXIV_CANDIDATES:
    try:
        items = arxiv_query(title)
        rec = {"key": key, "query_title": title, "top_matches": items}
        res["arxiv"].append(rec)
        print("ARXIV", key, "->", items[0]["id"] if items else None, items[0]["title"][:70] if items else "")
    except Exception as e:
        res["errors"].append({"key": key, "source": "arxiv", "error": str(e)})
        print("ERR arxiv", key, e)
    time.sleep(0.8)
(DATA / "reference_verification.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
print("errors", len(res["errors"]))

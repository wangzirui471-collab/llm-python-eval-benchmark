# -*- coding: utf-8 -*-
"""补充参考文献核验：OpenAlex（DOI）+ arXiv id_list 批量 API（单次请求，避免 429）。
仅记录 API 实际返回，失败项如实标记未核验。"""
from __future__ import annotations
import json, os, re, ssl, sys, time, urllib.parse, urllib.request, urllib.error
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)
DATA = ROOT / "reports" / "data"
CTX = ssl._create_unverified_context()
UA = "ReferenceAudit/1.0 (mailto:research@example.org)"


def fetch(url: str, tries: int = 3, timeout: int = 25, sleep: float = 3.0) -> bytes:
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
            with urllib.request.urlopen(req, context=CTX, timeout=timeout) as r:
                return r.read()
        except Exception as e:
            last = e
            if isinstance(e, urllib.error.HTTPError) and e.code == 429:
                time.sleep(sleep * (i + 2))
            else:
                time.sleep(1.5 * (i + 1))
    raise RuntimeError(f"fetch failed {url}: {last}")


DOIS = [
    ("Cochran1950", "10.1093/biomet/37.3-4.256"),
    ("Wilson1927", "10.1080/01621459.1927.10502953"),
    ("MultiPL-E", "10.1109/TSE.2023.3267446"),
    ("AlphaCode", "10.1126/science.abq1158"),
    ("Asleep", "10.1109/SP46214.2022.9833571"),
    ("McNemar1947", "10.1007/BF02295996"),
    ("Efron1979", "10.1214/aos/1176344552"),
    ("Holm1979-check", "10.2307/4615733"),
]
ARXIV_IDS = ["2105.09938", "2207.10397", "2304.05128", "2303.11366", "2405.15793", "2407.01489", "2306.05685", "2411.00640"]

out = {"openalex_dois": [], "arxiv_id_list": [], "errors": []}
for key, doi in DOIS:
    try:
        url = "https://api.openalex.org/works/https://doi.org/" + doi
        data = json.loads(fetch(url, timeout=25).decode("utf-8"))
        out["openalex_dois"].append({
            "key": key, "doi": doi,
            "title": data.get("title"), "year": data.get("publication_year"),
            "date": data.get("publication_date"),
            "host": (data.get("primary_location") or {}).get("source", {}).get("display_name") if (data.get("primary_location") or {}).get("source") else None,
            "biblio": data.get("biblio"),
            "authors": [a.get("author", {}).get("display_name") for a in (data.get("authorships") or [])][:8],
            "type": data.get("type"),
        })
        print("OPENALEX", key, "->", data.get("title"), data.get("publication_year"), data.get("biblio"))
    except Exception as e:
        out["errors"].append({"key": key, "source": "openalex", "error": str(e)})
        print("ERR openalex", key, e)
    time.sleep(1.2)

try:
    url = "https://export.arxiv.org/api/query?id_list=" + ",".join(ARXIV_IDS) + "&max_results=20"
    raw = fetch(url, tries=4, timeout=35, sleep=6).decode("utf-8", errors="replace")
    ns = {"a": "http://www.w3.org/2005/Atom"}
    root = ET.fromstring(raw)
    for e in root.findall("a:entry", ns):
        out["arxiv_id_list"].append({
            "id": (e.findtext("a:id", default="", namespaces=ns) or "").strip(),
            "title": re.sub(r"\s+", " ", (e.findtext("a:title", default="", namespaces=ns) or "").strip()),
            "published": (e.findtext("a:published", default="", namespaces=ns) or "")[:10],
            "authors": [a.findtext("a:name", default="", namespaces=ns) for a in e.findall("a:author", ns)],
            "journal_ref": (e.findtext("{http://arxiv.org/schemas/atom}journal_ref", default="", namespaces=None) or "").strip() if False else None,
        })
        print("ARXIV", out["arxiv_id_list"][-1]["id"], out["arxiv_id_list"][-1]["title"][:80])
except Exception as e:
    out["errors"].append({"key": "arxiv_id_list", "source": "arxiv", "error": str(e)})
    print("ERR arxiv", e)

(DATA / "reference_verification_openalex_arxiv.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
print("errors", len(out["errors"]))

# -*- coding: utf-8 -*-
"""生成投稿修订版交付文件：paper_final_revised.docx / paper_final_revised.pdf 及验收报告。
不修改冻结的原始实验数据；只读取 paper_final.md/paper_figures 并输出新文件。"""
from __future__ import annotations
import json, os, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.chdir(ROOT)
sys.path.insert(0, str(ROOT))
OUT = ROOT / "submission_revision"

import build_paper_docx as bd
bd.MD_PATH = ROOT / "paper_final.md"
bd.DOCX_PATH = ROOT / "paper_final_revised.docx"
bd.REPORT_PATH = OUT / "paper_final_revised_QA_report.txt"
bd.build()
res = bd.validate()
text = bd.write_report(res)
print(text.splitlines()[2] if len(text.splitlines()) > 2 else text[:120])
if res["issues"]:
    print("ISSUES:", res["issues"])

env = dict(os.environ)
env["PAPER_MD_PATH"] = str(ROOT / "paper_final.md")
env["PAPER_PDF_OUT"] = str(ROOT / "paper_final_revised.pdf")
env["PAPER_HTML_OUT"] = str(OUT / "data" / "paper_final_revised_print.html")
subprocess.run([sys.executable, "build_paper_pdf.py"], check=True, env=env)
print("revised deliverables built:", bd.DOCX_PATH.name, bd.DOCX_PATH.stat().st_size,
      (ROOT / "paper_final_revised.pdf").stat().st_size)

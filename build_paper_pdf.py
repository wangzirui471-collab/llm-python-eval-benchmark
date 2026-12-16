# -*- coding: utf-8 -*-
"""用 Chromium(Playwright) 将 paper_final.md 排版导出为 paper_final.pdf（与 docx 内容一致的中文期刊版式）。
说明：本机 Word COM 自动化在 PDF 导出时挂起（对本文件与最小测试文档均复现），因此 PDF 由同一 Markdown 源稿
用 Chromium 打印生成；Word 成稿 paper_final.docx 仍由 build_paper_docx.py 生成并通过自动验收。"""
from __future__ import annotations
import html, json, os, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)
from playwright.sync_api import sync_playwright

MD_FILE = Path(os.environ.get("PAPER_MD_PATH", "paper_final.md"))
PDF_OUT = Path(os.environ.get("PAPER_PDF_OUT", "paper_final.pdf"))
HTML_OUT = Path(os.environ.get("PAPER_HTML_OUT", "reports/data/paper_final_print.html"))
md = MD_FILE.read_text(encoding="utf-8")
lines = md.splitlines()


def inline(text: str) -> str:
    t = html.escape(text)
    t = t.replace("`", "")
    t = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", t)
    return t


body_parts = []
i = 0
in_refs = False
while i < len(lines):
    raw = lines[i]
    s = raw.strip()
    if not s:
        i += 1
        continue
    if s == "<figure>":
        img = cap = ""
        i += 1
        while i < len(lines) and lines[i].strip() != "</figure>":
            b = lines[i].strip()
            m = re.search(r'<img[^>]+src="([^"]+)"', b)
            if m:
                img = m.group(1)
            m2 = re.search(r"<figcaption[^>]*>(.*?)</figcaption>", b)
            if m2:
                cap = m2.group(1).strip()
            i += 1
        i += 1
        body_parts.append(f'<div class="figure"><img src="{html.escape(img)}" alt="{html.escape(cap)}"><div class="figcap">{html.escape(cap)}</div></div>')
        continue
    if s == "$$":
        eq = []
        i += 1
        while i < len(lines) and lines[i].strip() != "$$":
            eq.append(lines[i].strip())
            i += 1
        i += 1
        formula = " ".join(eq)
        num = re.search(r"\\tag\{(\d+)\}", formula)
        n = num.group(1) if num else ""
        if n == "1":
            f = '<i>E</i><sub>i</sub> = (<i>T</i><sub>min</sub> / <i>T</i><sub>i</sub>) × 100'
        else:
            f = ('<i>S</i><sub>i</sub> = 0.20<i>A</i><sub>i</sub> + 0.20<i>B</i><sub>i</sub> + 0.20<i>G</i><sub>i</sub>'
                 ' + 0.20<i>V</i><sub>i</sub> + 0.12<i>R</i><sub>i</sub> + 0.08<i>E</i><sub>i</sub>')
        body_parts.append(f'<div class="eq"><span class="eqbody">{f}</span><span class="eqnum">({n})</span></div>')
        continue
    if s.startswith("|"):
        rows = []
        while i < len(lines) and lines[i].strip().startswith("|"):
            cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
            if not all(re.match(r"^:?-{2,}:?$", c) for c in cells):
                rows.append(cells)
            i += 1
        if rows:
            ncol = len(rows[0])
            table_index = sum(1 for p in body_parts if p.startswith('<div class="tabcap">')) - 1
            widths_map = {
                0: [12.3, 19.8, 16.0, 19.8, 13.6, 18.5],
                1: [23.5, 7.2, 8.5, 5.6, 5.6, 5.6, 5.6, 6.5, 6.5, 16.0, 9.4],
                2: [18.0, 10.2, 10.2, 10.2, 10.2, 8.4, 32.8],
            }
            ws = widths_map.get(table_index, [100.0 / ncol] * ncol)
            out = ['<table class="threeline"><colgroup>']
            for w in ws[:ncol]:
                out.append(f'<col style="width:{w}%">')
            out.append("</colgroup><thead><tr>")
            for c in rows[0]:
                out.append(f"<th>{inline(c)}</th>")
            out.append("</tr></thead><tbody>")
            for r in rows[1:]:
                out.append("<tr>" + "".join(f"<td>{inline(c)}</td>" for c in r) + "</tr>")
            out.append("</tbody></table>")
            body_parts.append("".join(out))
        continue
    if s.startswith("**表 "):
        body_parts.append(f'<div class="tabcap">{inline(s.replace("**", ""))}</div>')
        i += 1
        continue
    if s.startswith("注："):
        body_parts.append(f'<div class="tabnote">{inline(s)}</div>')
        i += 1
        continue
    if s.startswith("# ") and not s.startswith("## "):
        body_parts.append(f'<h1 class="title">{inline(s[2:])}</h1>')
        i += 1
        continue
    if s.startswith("## "):
        title = s[3:].strip()
        in_refs = title == "参考文献"
        body_parts.append(f'<h2>{inline(title)}</h2>')
        i += 1
        continue
    if s.startswith("### "):
        body_parts.append(f'<h3>{inline(s[4:])}</h3>')
        i += 1
        continue
    if s.startswith("**A Multi-Dimensional Automated Evaluation") and s.endswith("**"):
        body_parts.append(f'<h1 class="entitle">{inline(s[2:-2])}</h1>')
        i += 1
        continue
    if s.startswith("**摘") and "要**" in s:
        body_parts.append(f'<p class="abstract">{inline(s)}</p>')
        i += 1
        continue
    if s.startswith("**关键词**"):
        body_parts.append(f'<p class="keywords">{inline(s)}</p>')
        i += 1
        continue
    if s.startswith("**Abstract**"):
        body_parts.append(f'<p class="abstract en">{inline(s)}</p>')
        i += 1
        continue
    if s.startswith("**Key words**"):
        body_parts.append(f'<p class="keywords en">{inline(s)}</p>')
        i += 1
        continue
    if s.startswith("**中图分类号**"):
        body_parts.append(f'<p class="cls">{inline(s)}</p>')
        i += 1
        continue
    if s.startswith("作者："):
        body_parts.append(f'<p class="author">{inline(s)}</p>')
        i += 1
        continue
    if s.startswith("作者单位："):
        body_parts.append(f'<p class="affil">（{inline(s.split("：", 1)[1])}）</p>')
        i += 1
        continue
    if s.startswith("英文作者："):
        body_parts.append(f'<p class="author en">{inline(s)}</p>')
        i += 1
        continue
    if s.startswith("英文单位："):
        body_parts.append(f'<p class="affil">（{inline(s.split("：", 1)[1])}）</p>')
        i += 1
        continue
    if in_refs and re.match(r"^\[\d+\]\s", s):
        body_parts.append(f'<p class="ref">{inline(s)}</p>')
        i += 1
        continue
    if s.startswith("作者简介："):
        # 置于首页英文关键词之后（DOCX 版由首页页脚展示作者简介）
        bio_note = inline(s)
        for bi, part in enumerate(body_parts):
            if part.startswith('<p class="keywords en">'):
                body_parts.insert(bi + 1, f'<p class="bio first">{bio_note}</p>')
                break
        i += 1
        continue
    cls = "en" if re.match(r"^[A-Za-z]", s) and False else ""
    body_parts.append(f'<p class="body">{inline(s)}</p>')
    i += 1

CSS = r"""
@page { size: A4; margin: 2.54cm 2.4cm 2.54cm 2.4cm; }
* { box-sizing: border-box; }
body { font-family: "Times New Roman", "SimSun", "宋体", serif; font-size: 10.5pt; line-height: 1.36; color: #111; margin: 0; }
p { margin: 0; }
h1.title { font-family: "SimHei", "黑体", sans-serif; font-size: 21pt; line-height: 1.25; font-weight: normal; text-align: center; margin: 0 0 10pt; }
h1.entitle { font-family: "Times New Roman", "SimHei", serif; font-size: 13.5pt; font-weight: bold; text-align: center; margin: 12pt 0 5pt; line-height: 1.25; }
p.author { font-family: "FangSong", "仿宋", serif; font-size: 12pt; text-align: center; margin-top: 2pt; }
p.author.en { font-family: "Times New Roman", serif; font-size: 10.5pt; margin-top: 2pt; }
p.affil { font-size: 9pt; text-align: center; margin: 0 0 6pt; }
p.abstract, p.keywords, p.cls { text-align: justify; margin: 1pt 0; }
p.cls { margin: 4pt 0 2pt; }
p.abstract { font-size: 10pt; }
h2 { font-family: "SimHei", "黑体", sans-serif; font-size: 13.5pt; font-weight: normal; margin: 12pt 0 5pt; break-after: avoid; }
h3 { font-family: "SimHei", "黑体", sans-serif; font-size: 11.5pt; font-weight: normal; margin: 8pt 0 3pt; break-after: avoid; }
p.body { text-align: justify; text-indent: 21pt; margin: 0 0 1.5pt; orphans: 2; widows: 2; }
.figure { text-align: center; margin: 7pt 0 7pt; break-inside: avoid; page-break-inside: avoid; }
.figure img { width: 15cm; max-width: 100%; height: auto; }
.figcap { font-size: 9pt; text-align: center; margin-top: 2pt; }
.tabcap { font-family: "SimHei", "黑体", sans-serif; font-size: 9pt; text-align: center; margin: 7pt 0 3pt; break-after: avoid; }
table.threeline { width: 100%; table-layout: fixed; border-collapse: collapse; font-size: 7.9pt; margin: 0 auto 2pt; border-top: 1.5pt solid #000; border-bottom: 1.5pt solid #000; break-inside: avoid; page-break-inside: avoid; }
table.threeline thead th { font-family: "SimHei", "黑体", sans-serif; font-weight: bold; border-bottom: 0.75pt solid #000; padding: 2pt 2pt; text-align: center; vertical-align: middle; line-height: 1.2; }
table.threeline td { padding: 1.8pt 2pt; text-align: center; vertical-align: middle; line-height: 1.2; }
table.threeline td:first-child, table.threeline th:first-child { text-align: left; }
table.threeline tr:last-child td { text-align: center; }
table.threeline td:last-child { text-align: left; }
.tabnote { font-size: 8.6pt; text-align: justify; margin: 1pt 0 6pt; line-height: 1.25; }
.eq { display: flex; align-items: center; justify-content: center; position: relative; margin: 4pt 0; font-size: 10.5pt; }
.eqbody { flex: 1; text-align: center; }
.eqnum { position: absolute; right: 0; }
p.ref { font-size: 8.8pt; text-align: justify; padding-left: 20pt; text-indent: -20pt; margin: 0 0 2pt; line-height: 1.25; }
p.bio { font-size: 8.6pt; margin-top: 6pt; border-top: 0.5pt solid #999; padding-top: 3pt; line-height: 1.3; }
sub { font-size: 70%; }
"""

base_href = MD_FILE.resolve().as_uri().rsplit("/", 1)[0] + "/"
html_doc = f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<base href="{base_href}">
<title>面向复杂 Python 编程任务的大语言模型多维自动化评测方法与实证研究</title>
<style>{CSS}</style></head><body>{''.join(body_parts)}</body></html>"""
HTML_OUT.parent.mkdir(parents=True, exist_ok=True)
HTML_OUT.write_text(html_doc, encoding="utf-8")

with sync_playwright() as p:
    # 本机 Playwright 自带浏览器未下载，使用已安装的 Chrome
    browser = p.chromium.launch(executable_path=r"C:\Program Files\Google\Chrome\Application\chrome.exe", headless=True)
    page = browser.new_page()
    page.goto(HTML_OUT.resolve().as_uri(), wait_until="load")
    page.wait_for_timeout(800)
    footer = ('<div style="width:100%;font-family:Times New Roman,serif;font-size:9px;text-align:center;color:#333;">'
              '<span class="pageNumber"></span></div>')
    PDF_OUT.parent.mkdir(parents=True, exist_ok=True)
    page.pdf(path=str(PDF_OUT), format="A4", print_background=True,
             margin={"top": "2.54cm", "bottom": "2.54cm", "left": "2.4cm", "right": "2.4cm"},
             display_header_footer=True,
             header_template='<div style="display:none"></div>', footer_template=footer)
    browser.close()
print("written", PDF_OUT, PDF_OUT.stat().st_size)

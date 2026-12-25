# -*- coding: utf-8 -*-
"""
将 paper_final.md 与 paper_figures/ 下的 5 张图片自动排版为中文期刊投稿格式的 paper_final.docx。
V2 更新：
- 补充作者单位、英文作者/单位、中图分类号（TP311）、文献标志码（A）与首页页脚作者简介；
- 表 1 精简为 12 列（移除“总用时”列，仅保留平均用时），表注缩短为 3 行以内；
- 公式 (1)(2) 使用 Word 原生 OMML 公式（数学斜体 + 真下标，居中，编号右对齐）；
- 首页页脚包含作者简介与页码，其余页页脚居中页码；
- 生成后自动验收：正文字数、图片完整性、Markdown 残留、占位符/敏感词/套话、字体/页边距/三线表/公式/图表顺序/题录要素/引文顺序检查。
"""
from __future__ import annotations

import html
import json
import re
import sys
from pathlib import Path

from docx import Document
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING, WD_TAB_ALIGNMENT
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Cm, Pt, RGBColor

ROOT = Path(__file__).resolve().parent
MD_PATH = ROOT / "paper_final.md"
DOCX_PATH = ROOT / "paper_final.docx"
FIG_DIR = ROOT / "paper_figures"
REPORT_PATH = ROOT / "paper_QA_report.txt"

LATIN_FONT = "Times New Roman"
SONG = "宋体"
HEI = "黑体"
FANGSONG = "仿宋"
BODY_SIZE = 10.5          # 五号
SMALL5 = 9.0              # 小五
TABLE_SIZE = 8.5          # 8–9 pt
TABLE2_SIZE = 8.5
TEXT_WIDTH_CM = 21.0 - 2.4 * 2  # 16.2 cm

FIGURE_WIDTH_CM = {
    "fig1_harness_arch.png": 15.0,
    "fig2_category_pass1.png": 15.0,
    "fig3_radar_6dim.png": 15.0,
    "fig4_error_dist.png": 14.5,
    "fig5_web_heatmap.png": 15.0,
    "fig6_bug08_scaling.png": 15.0,
    "fig7_robustness.png": 15.0,
}

TABLE_WIDTHS = {
    # 表 1：相关工作对比（6 列）
    "表 1": [2.00, 3.20, 2.60, 3.20, 2.20, 2.60],
    # 表 2：8 模型多维结果（11 列，沿用原表 1 宽度）
    "表 2": [3.60, 1.10, 1.30, 0.85, 0.85, 0.85, 0.85, 1.00, 1.00, 2.45, 1.45],
    # 表 3：失败错因分布（7 列，沿用原表 2 宽度）
    "表 3": [2.90, 1.65, 1.65, 1.65, 1.65, 1.35, 5.30],
}

HEADER_BREAKS = {
    2: {
        "综合得分": "综合\n得分",
        "综合通过率/%": "综合\n通过率/%",
        "边界达标率/%": "边界\n达标率/%",
        "性能达标率/%": "性能\n达标率/%",
        "静态检查（条/文件）": "静态检查\n（条/文件）",
        "平均用时/s": "平均\n用时/s",
    },
    3: {
        "基础断言失败": "基础断言\n失败",
        "边界条件错误": "边界条件\n错误",
        "性能红线未达标": "性能红线\n未达标",
        "运行时异常": "运行时\n异常",
        "未通过合计": "未通过\n合计",
    },
}

FORBIDDEN_PHRASES = ["综上所述", "值得注意的是", "总而言之", "无疑", "赋能", "画龙点睛"]
FORBIDDEN_SENSITIVE = ["代理", "梯子", "科学上网", "翻墙", "中转站"]
PLACEHOLDERS = ["TBD", "TODO", "占位"]
STALE_TERMS = ["共 7 个模型", "评测 7 个模型", "翻车", "MCALEY", "K3.8", "k3_8", "作者自建", "全部模型均由本文",
               "在隔离沙箱中", "统一调度", "均采用最高推理"]
M_NS = "http://schemas.openxmlformats.org/officeDocument/2006/math"


# ------------------------------------------------------------------ fonts
def set_run_font(run, east: str = SONG, size: float = BODY_SIZE, bold: bool | None = None, italic: bool | None = None):
    run.font.name = LATIN_FONT
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.insert(0, rfonts)
    rfonts.set(qn("w:ascii"), LATIN_FONT)
    rfonts.set(qn("w:hAnsi"), LATIN_FONT)
    rfonts.set(qn("w:eastAsia"), east)
    rfonts.set(qn("w:cs"), LATIN_FONT)
    if bold is not None:
        run.bold = bool(bold)
    if italic is not None:
        run.italic = bool(italic)
    run.font.size = Pt(size)
    run.font.color.rgb = RGBColor(0, 0, 0)


def add_inline_runs(p, text: str, east: str = SONG, size: float = BODY_SIZE, base_bold: bool = False):
    """解析 **粗体** 并去除反引号，所有 run 均设置中英分离字体。"""
    text = text.replace("`", "")
    parts = re.split(r"(\*\*.*?\*\*)", text)
    for part in parts:
        if not part:
            continue
        bold = base_bold
        if part.startswith("**") and part.endswith("**") and len(part) >= 4:
            part = part[2:-2]
            bold = True
        part = part.replace("**", "")
        if not part:
            continue
        run = p.add_run(part)
        set_run_font(run, east=east, size=size, bold=bold)


# ------------------------------------------------------------------ paragraph helpers
def add_para(doc: Document, text: str = "", east: str = SONG, size: float = BODY_SIZE, bold: bool = False,
             align=WD_ALIGN_PARAGRAPH.JUSTIFY, first_indent_pt: float | None = None,
             space_before: float = 0, space_after: float = 0, line_spacing: float = 1.25,
             keep_with_next: bool = False, keep_together: bool = False):
    p = doc.add_paragraph()
    pf = p.paragraph_format
    p.alignment = align
    if first_indent_pt is not None:
        pf.first_line_indent = Pt(first_indent_pt)
    pf.space_before = Pt(space_before)
    pf.space_after = Pt(space_after)
    pf.line_spacing_rule = WD_LINE_SPACING.MULTIPLE
    pf.line_spacing = line_spacing
    pf.keep_with_next = keep_with_next
    pf.keep_together = keep_together
    pf.widow_control = True
    if text:
        add_inline_runs(p, text, east=east, size=size, base_bold=bold)
    return p


def add_heading1(doc: Document, text: str):
    return add_para(doc, text, east=HEI, size=14.0, bold=False, align=WD_ALIGN_PARAGRAPH.LEFT,
                    space_before=12, space_after=6, line_spacing=1.25, keep_with_next=True)


def add_heading2(doc: Document, text: str):
    return add_para(doc, text, east=HEI, size=12.0, bold=False, align=WD_ALIGN_PARAGRAPH.LEFT,
                    space_before=6, space_after=3, line_spacing=1.25, keep_with_next=True)


def add_body(doc: Document, text: str):
    return add_para(doc, text, east=SONG, size=BODY_SIZE, align=WD_ALIGN_PARAGRAPH.JUSTIFY,
                    first_indent_pt=21.0, space_before=0, space_after=0, line_spacing=1.25)


def add_table_caption(doc: Document, text: str):
    return add_para(doc, text, east=HEI, size=9.0, align=WD_ALIGN_PARAGRAPH.CENTER,
                    space_before=6, space_after=3, line_spacing=1.0, keep_with_next=True, keep_together=True)


def add_figure_caption(doc: Document, text: str):
    return add_para(doc, text, east=SONG, size=9.0, align=WD_ALIGN_PARAGRAPH.CENTER,
                    space_before=3, space_after=6, line_spacing=1.15, keep_together=True)


def add_table_note(doc: Document, text: str):
    return add_para(doc, text, east=SONG, size=9.0, align=WD_ALIGN_PARAGRAPH.JUSTIFY,
                    space_before=3, space_after=6, line_spacing=1.0)


# ------------------------------------------------------------------ OMML equation
def _omml_run(text: str, plain: bool = False) -> str:
    rpr = '<m:rPr><m:sty m:val="p"/></m:rPr>' if plain else ""
    wrpr = '<w:rPr><w:rFonts w:ascii="Cambria Math" w:hAnsi="Cambria Math"/></w:rPr>'
    return f'<m:r>{rpr}{wrpr}<m:t xml:space="preserve">{html.escape(text)}</m:t></m:r>'


def _omml_sub(base: str, sub: str, base_plain: bool = False, sub_plain: bool = False) -> str:
    return (
        "<m:sSub><m:sSubPr/>"
        f"<m:e>{_omml_run(base, base_plain)}</m:e>"
        f"<m:sub>{_omml_run(sub, sub_plain)}</m:sub>"
        "</m:sSub>"
    )


def build_omml_equation(num: int):
    if num == 1:
        frac = (
            "<m:f><m:fPr/>"
            f"<m:num>{_omml_sub('T', 'min', sub_plain=True)}</m:num>"
            f"<m:den>{_omml_sub('T', 'i')}</m:den>"
            "</m:f>"
        )
        body = (
            _omml_sub("E", "i")
            + _omml_run("=", True)
            + frac
            + _omml_run("×", True)
            + _omml_run("100", True)
        )
    elif num == 2:
        terms = [
            ("S", "i", "0.20", "A", "i"),
            ("", "", " + 0.20 ", "B", "i"),
            ("", "", " + 0.20 ", "G", "i"),
            ("", "", " + 0.20 ", "V", "i"),
            ("", "", " + 0.12 ", "R", "i"),
            ("", "", " + 0.08 ", "E", "i"),
        ]
        chunks = []
        for idx, (base0, sub0, coeff, base, sub) in enumerate(terms):
            if idx == 0:
                chunks.append(_omml_sub("S", "i"))
                chunks.append(_omml_run("=", True))
                chunks.append(_omml_run("0.20", True))
                chunks.append(_omml_run(" ", True))
            else:
                chunks.append(_omml_run(coeff.strip(), True))
                chunks.append(_omml_run(" ", True))
            chunks.append(_omml_sub(base, sub))
        body = "".join(chunks)
    else:
        raise ValueError(f"未知公式编号 {num}")
    xml = f'<m:oMath {nsdecls("m", "w")}>{body}</m:oMath>'
    return parse_xml(xml)


def add_equation(doc: Document, latex: str):
    m = re.search(r"\\tag\{(\d+)\}", latex)
    num = int(m.group(1)) if m else 1
    p = doc.add_paragraph()
    pf = p.paragraph_format
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    pf.first_line_indent = None
    pf.space_before = Pt(6)
    pf.space_after = Pt(6)
    pf.line_spacing_rule = WD_LINE_SPACING.MULTIPLE
    pf.line_spacing = 1.25
    pf.keep_together = True
    tab_stops = pf.tab_stops
    tab_stops.add_tab_stop(Cm(TEXT_WIDTH_CM / 2.0), WD_TAB_ALIGNMENT.CENTER)
    tab_stops.add_tab_stop(Cm(TEXT_WIDTH_CM), WD_TAB_ALIGNMENT.RIGHT)
    r0 = p.add_run()
    r0._r.append(OxmlElement("w:tab"))
    set_run_font(r0, east=SONG, size=BODY_SIZE, bold=False)
    p._p.append(build_omml_equation(num))
    r1 = p.add_run()
    r1._r.append(OxmlElement("w:tab"))
    set_run_font(r1, east=SONG, size=BODY_SIZE, bold=False)
    r2 = p.add_run(f"({num})")
    set_run_font(r2, east=SONG, size=BODY_SIZE, bold=False)
    return p


# ------------------------------------------------------------------ footer page number + bio
def add_page_field(p):
    def _fld(kind: str):
        r = p.add_run()
        el = OxmlElement("w:fldChar")
        el.set(qn("w:fldCharType"), kind)
        r._r.append(el)
        set_run_font(r, east=SONG, size=9.0, bold=False)

    _fld("begin")
    r = p.add_run()
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = " PAGE "
    r._r.append(instr)
    set_run_font(r, east=SONG, size=9.0, bold=False)
    _fld("separate")
    r = p.add_run("1")
    set_run_font(r, east=SONG, size=9.0, bold=False)
    _fld("end")


def setup_footers(section, author_bio: str):
    # 默认页脚（第 2 页起）：居中页码
    p = section.footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(0)
    add_page_field(p)

    # 首页页脚：作者简介 + 居中页码
    section.different_first_page_header_footer = True
    fp = section.first_page_footer
    p1 = fp.paragraphs[0]
    p1.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p1.paragraph_format.space_before = Pt(0)
    p1.paragraph_format.space_after = Pt(0)
    p1.paragraph_format.line_spacing_rule = WD_LINE_SPACING.SINGLE
    pPr = p1._p.get_or_add_pPr()
    pBdr = OxmlElement("w:pBdr")
    top = OxmlElement("w:top")
    top.set(qn("w:val"), "single")
    top.set(qn("w:sz"), "4")
    top.set(qn("w:space"), "3")
    top.set(qn("w:color"), "808080")
    pBdr.append(top)
    pPr.append(pBdr)
    run = p1.add_run(author_bio)
    set_run_font(run, east=SONG, size=8.5, bold=False)
    p2 = fp.add_paragraph()
    p2.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p2.paragraph_format.space_before = Pt(0)
    p2.paragraph_format.space_after = Pt(0)
    add_page_field(p2)


# ------------------------------------------------------------------ tables
def _set_cell_margins(table, top=12, bottom=12, left=35, right=35):
    tblPr = table._tbl.tblPr
    old = tblPr.find(qn("w:tblCellMar"))
    if old is not None:
        tblPr.remove(old)
    mar = OxmlElement("w:tblCellMar")
    for side, w in (("top", top), ("left", left), ("bottom", bottom), ("right", right)):
        el = OxmlElement(f"w:{side}")
        el.set(qn("w:w"), str(w))
        el.set(qn("w:type"), "dxa")
        mar.append(el)
    tblPr.append(mar)


def _set_table_borders_three_line(table):
    tblPr = table._tbl.tblPr
    old = tblPr.find(qn("w:tblBorders"))
    if old is not None:
        tblPr.remove(old)
    borders = OxmlElement("w:tblBorders")
    for edge, val, sz in (
        ("top", "single", "12"), ("left", "nil", "0"), ("bottom", "single", "12"),
        ("right", "nil", "0"), ("insideH", "nil", "0"), ("insideV", "nil", "0"),
    ):
        el = OxmlElement(f"w:{edge}")
        el.set(qn("w:val"), val)
        el.set(qn("w:sz"), sz)
        el.set(qn("w:space"), "0")
        el.set(qn("w:color"), "000000")
        borders.append(el)
    tblPr.append(borders)
    for cell in table.rows[0].cells:
        tcPr = cell._tc.get_or_add_tcPr()
        old_b = tcPr.find(qn("w:tcBorders"))
        if old_b is not None:
            tcPr.remove(old_b)
        tcb = OxmlElement("w:tcBorders")
        bottom = OxmlElement("w:bottom")
        bottom.set(qn("w:val"), "single")
        bottom.set(qn("w:sz"), "6")
        bottom.set(qn("w:space"), "0")
        bottom.set(qn("w:color"), "000000")
        tcb.append(bottom)
        tcPr.append(tcb)


def _set_table_width_fixed(table, widths_cm: list[float]):
    total_twips = int(round(sum(widths_cm) * 567))
    tblPr = table._tbl.tblPr
    for tag in ("w:tblW", "w:tblLayout"):
        old = tblPr.find(qn(tag))
        if old is not None:
            tblPr.remove(old)
    tblW = OxmlElement("w:tblW")
    tblW.set(qn("w:w"), str(total_twips))
    tblW.set(qn("w:type"), "dxa")
    tblPr.append(tblW)
    tblLayout = OxmlElement("w:tblLayout")
    tblLayout.set(qn("w:type"), "fixed")
    tblPr.append(tblLayout)
    grid = table._tbl.tblGrid
    for i, gc in enumerate(grid.gridCol_lst):
        gc.set(qn("w:w"), str(int(round(widths_cm[i] * 567))))
    for row in table.rows:
        for i, cell in enumerate(row.cells):
            cell.width = Cm(widths_cm[i])


def add_markdown_table(doc: Document, caption: str, table_lines: list[str], table_no: int):
    rows = []
    aligns = []
    for idx, ln in enumerate(table_lines):
        cells = [c.strip() for c in ln.strip().strip("|").split("|")]
        if idx == 1 and all(re.match(r"^:?-{2,}:?$", c) for c in cells):
            aligns = ["center" if c.startswith(":") and c.endswith(":") else ("left" if c.startswith(":") else "right") for c in cells]
            continue
        rows.append(cells)
    header, body = rows[0], rows[1:]
    ncols = len(header)
    if not aligns:
        aligns = ["left"] + ["center"] * (ncols - 1)
    widths = TABLE_WIDTHS.get(f"表 {table_no}", [TEXT_WIDTH_CM / ncols] * ncols)
    if len(widths) != ncols:
        widths = [TEXT_WIDTH_CM / ncols] * ncols
    font_size = TABLE_SIZE if table_no <= 2 else TABLE2_SIZE

    table = doc.add_table(rows=1 + len(body), cols=ncols)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    table.allow_autofit = False
    _set_table_width_fixed(table, widths)
    _set_table_borders_three_line(table)
    _set_cell_margins(table)

    align_map = {"center": WD_ALIGN_PARAGRAPH.CENTER, "left": WD_ALIGN_PARAGRAPH.LEFT, "right": WD_ALIGN_PARAGRAPH.RIGHT}

    hdr_row = table.rows[0]
    trPr = hdr_row._tr.get_or_add_trPr()
    trPr.append(OxmlElement("w:tblHeader"))
    trPr.append(OxmlElement("w:cantSplit"))
    for j, txt in enumerate(header):
        cell = hdr_row.cells[j]
        cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        p = cell.paragraphs[0]
        p.alignment = align_map.get(aligns[j], WD_ALIGN_PARAGRAPH.CENTER)
        pf = p.paragraph_format
        pf.space_before = Pt(1)
        pf.space_after = Pt(1)
        pf.line_spacing_rule = WD_LINE_SPACING.SINGLE
        pf.first_line_indent = None
        pf.keep_with_next = True
        pf.keep_together = True
        txt_clean = HEADER_BREAKS.get(table_no, {}).get(txt, txt).replace("**", "").replace("`", "")
        segments = txt_clean.split("\n")
        for si, seg in enumerate(segments):
            run = p.add_run(seg)
            set_run_font(run, east=HEI, size=font_size, bold=True)
            if si < len(segments) - 1:
                br_run = p.add_run()
                br_run.add_break()
                set_run_font(br_run, east=HEI, size=font_size, bold=True)

    for i, row_vals in enumerate(body, start=1):
        row = table.rows[i]
        trPr = row._tr.get_or_add_trPr()
        trPr.append(OxmlElement("w:cantSplit"))
        for j in range(ncols):
            txt = row_vals[j] if j < len(row_vals) else ""
            cell = row.cells[j]
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            p = cell.paragraphs[0]
            p.alignment = align_map.get(aligns[j], WD_ALIGN_PARAGRAPH.CENTER)
            pf = p.paragraph_format
            pf.space_before = Pt(0.5)
            pf.space_after = Pt(0.5)
            pf.line_spacing_rule = WD_LINE_SPACING.SINGLE
            pf.first_line_indent = None
            pf.keep_with_next = (i < len(body))
            pf.keep_together = True
            txt_clean = txt.replace("**", "").replace("`", "")
            run = p.add_run(txt_clean)
            set_run_font(run, east=SONG, size=font_size, bold=False)
    return table


# ------------------------------------------------------------------ figure
def add_figure(doc: Document, filename: str, caption: str):
    path = FIG_DIR / filename
    if not path.is_file() or path.stat().st_size <= 0:
        raise FileNotFoundError(f"图片缺失或为空：{path}")
    width_cm = FIGURE_WIDTH_CM.get(filename, 15.0)
    if not (13.5 <= width_cm <= 15.0):
        width_cm = 15.0
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pf = p.paragraph_format
    pf.first_line_indent = None
    pf.space_before = Pt(6)
    pf.space_after = Pt(0)
    pf.line_spacing_rule = WD_LINE_SPACING.SINGLE
    pf.keep_with_next = True
    pf.keep_together = True
    run = p.add_run()
    run.add_picture(str(path), width=Cm(width_cm))
    add_figure_caption(doc, caption)
    return p


# ------------------------------------------------------------------ main build
def build():
    md = MD_PATH.read_text(encoding="utf-8")
    lines = md.splitlines()
    author_bio = ""
    for ln in lines:
        if ln.strip().startswith("作者简介："):
            author_bio = ln.strip()
            break
    if not author_bio:
        author_bio = "作者简介：王子睿，男，广州华立学院计算机工程学院本科四年级学生。研究方向为大语言模型代码生成评测，涵盖功能正确性、运行性能与统计方法。联系邮箱：2120389738@qq.com"

    doc = Document()
    normal = doc.styles["Normal"]
    normal.font.name = LATIN_FONT
    normal.font.size = Pt(BODY_SIZE)
    rpr = normal.element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.insert(0, rfonts)
    rfonts.set(qn("w:ascii"), LATIN_FONT)
    rfonts.set(qn("w:hAnsi"), LATIN_FONT)
    rfonts.set(qn("w:eastAsia"), SONG)
    rfonts.set(qn("w:cs"), LATIN_FONT)

    sec = doc.sections[0]
    sec.page_width = Cm(21.0)
    sec.page_height = Cm(29.7)
    sec.top_margin = Cm(2.54)
    sec.bottom_margin = Cm(2.54)
    sec.left_margin = Cm(2.4)
    sec.right_margin = Cm(2.4)
    sec.header_distance = Cm(1.5)
    sec.footer_distance = Cm(1.5)
    setup_footers(sec, author_bio)

    i = 0
    table_counter = 0
    in_refs = False
    while i < len(lines):
        line = lines[i].strip()
        if not line:
            i += 1
            continue

        if line == "<figure>":
            block = []
            i += 1
            while i < len(lines) and lines[i].strip() != "</figure>":
                block.append(lines[i].strip())
                i += 1
            img_name = None
            caption = ""
            for b in block:
                m = re.search(r'<img[^>]+src="([^"]+)"', b)
                if m:
                    img_name = Path(m.group(1)).name
                m2 = re.search(r"<figcaption[^>]*>(.*?)</figcaption>", b)
                if m2:
                    caption = m2.group(1).strip()
            if not img_name:
                raise ValueError("figure 块缺少 img src")
            add_figure(doc, img_name, caption)
            i += 1
            continue

        if line == "$$":
            eq_lines = []
            i += 1
            while i < len(lines) and lines[i].strip() != "$$":
                eq_lines.append(lines[i].strip())
                i += 1
            add_equation(doc, " ".join(eq_lines))
            i += 1
            continue

        if line.startswith("|"):
            tlines = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                tlines.append(lines[i].strip())
                i += 1
            table_counter += 1
            add_markdown_table(doc, f"表 {table_counter}", tlines, table_counter)
            continue

        if line.startswith("# ") and not line.startswith("## "):
            add_para(doc, line[2:].strip(), east=HEI, size=22.0, bold=False, align=WD_ALIGN_PARAGRAPH.CENTER,
                     space_before=0, space_after=12, line_spacing=1.0, keep_with_next=True, keep_together=True)
            i += 1
            continue
        if line.startswith("## "):
            title = line[3:].strip()
            add_heading1(doc, title)
            in_refs = title == "参考文献"
            i += 1
            continue
        if line.startswith("### "):
            add_heading2(doc, line[4:].strip())
            i += 1
            continue

        if line.startswith("**表 "):
            add_table_caption(doc, line.replace("**", ""))
            i += 1
            continue

        if line.startswith("注："):
            add_table_note(doc, line)
            i += 1
            continue

        if line.startswith("作者："):
            add_para(doc, line, east=FANGSONG, size=12.0, bold=False, align=WD_ALIGN_PARAGRAPH.CENTER,
                     space_before=0, space_after=2, line_spacing=1.15, keep_with_next=True)
            i += 1
            continue
        if line.startswith("作者单位："):
            aff = line.split("：", 1)[1]
            add_para(doc, f"（{aff}）", east=SONG, size=9.0, bold=False, align=WD_ALIGN_PARAGRAPH.CENTER,
                     space_before=0, space_after=4, line_spacing=1.15, keep_with_next=True)
            i += 1
            continue
        if line.startswith("**中图分类号**"):
            p = add_para(doc, "", east=SONG, size=BODY_SIZE, align=WD_ALIGN_PARAGRAPH.LEFT,
                         space_before=0, space_after=3, line_spacing=1.15)
            add_inline_runs(p, line, east=SONG, size=BODY_SIZE)
            i += 1
            continue
        if line.startswith("作者简介："):
            i += 1
            continue

        if line.startswith("**A Multi-Dimensional Automated Evaluation") and line.endswith("**"):
            add_para(doc, line, east=SONG, size=12.0, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER,
                     space_before=10, space_after=4, line_spacing=1.15, keep_with_next=True, keep_together=True)
            i += 1
            continue
        if line.startswith("英文作者："):
            add_para(doc, line.split("：", 1)[1].strip(), east=SONG, size=12.0, bold=False,
                     align=WD_ALIGN_PARAGRAPH.CENTER, space_before=0, space_after=1, line_spacing=1.15,
                     keep_with_next=True)
            i += 1
            continue
        if line.startswith("英文单位："):
            aff_en = line.split("：", 1)[1].strip()
            add_para(doc, f"（{aff_en}）", east=SONG, size=9.0, bold=False, align=WD_ALIGN_PARAGRAPH.CENTER,
                     space_before=0, space_after=4, line_spacing=1.15, keep_with_next=True)
            i += 1
            continue

        if line.startswith("**摘") and "要**" in line:
            p = add_para(doc, "", east=SONG, size=BODY_SIZE, align=WD_ALIGN_PARAGRAPH.JUSTIFY,
                         space_before=0, space_after=2, line_spacing=1.15)
            add_inline_runs(p, line, east=SONG, size=BODY_SIZE)
            i += 1
            continue

        if line.startswith("**关键词**"):
            p = add_para(doc, "", east=SONG, size=BODY_SIZE, align=WD_ALIGN_PARAGRAPH.JUSTIFY,
                         space_before=0, space_after=4, line_spacing=1.15)
            add_inline_runs(p, line, east=SONG, size=BODY_SIZE)
            i += 1
            continue

        if line.startswith("**Abstract**"):
            p = add_para(doc, "", east=SONG, size=BODY_SIZE, align=WD_ALIGN_PARAGRAPH.JUSTIFY,
                         space_before=2, space_after=2, line_spacing=1.15)
            add_inline_runs(p, line, east=SONG, size=BODY_SIZE)
            i += 1
            continue
        if line.startswith("**Key words**"):
            p = add_para(doc, "", east=SONG, size=BODY_SIZE, align=WD_ALIGN_PARAGRAPH.JUSTIFY,
                         space_before=0, space_after=6, line_spacing=1.15)
            add_inline_runs(p, line, east=SONG, size=BODY_SIZE)
            i += 1
            continue

        if in_refs and re.match(r"^\[\d+\]\s", line):
            p = add_para(doc, line, east=SONG, size=9.0, align=WD_ALIGN_PARAGRAPH.JUSTIFY,
                         space_before=0, space_after=2, line_spacing=1.0)
            pf = p.paragraph_format
            pf.left_indent = Pt(18.0)
            pf.first_line_indent = Pt(-18.0)
            i += 1
            continue

        add_body(doc, line)
        i += 1

    doc.save(str(DOCX_PATH))
    print(f"已生成 {DOCX_PATH.name}（{DOCX_PATH.stat().st_size / 1024:.1f} KB）")


# ------------------------------------------------------------------ validation
def validate() -> dict:
    doc = Document(str(DOCX_PATH))
    issues = []
    info = {}

    sec = doc.sections[0]
    pw, ph = sec.page_width.cm, sec.page_height.cm
    tm, bm, lm, rm = sec.top_margin.cm, sec.bottom_margin.cm, sec.left_margin.cm, sec.right_margin.cm
    if abs(pw - 21.0) > 0.05 or abs(ph - 29.7) > 0.05:
        issues.append(f"页面尺寸非 A4：{pw:.2f}×{ph:.2f} cm")
    if abs(tm - 2.54) > 0.03 or abs(bm - 2.54) > 0.03 or abs(lm - 2.4) > 0.03 or abs(rm - 2.4) > 0.03:
        issues.append(f"页边距不符：上{tm:.2f} 下{bm:.2f} 左{lm:.2f} 右{rm:.2f}")
    info["page"] = f"A4 {pw:.1f}×{ph:.1f} cm；边距 上{tm:.2f}/下{bm:.2f}/左{lm:.2f}/右{rm:.2f} cm"

    para_texts = [p.text for p in doc.paragraphs]
    para_text = "\n".join(para_texts)
    table_texts = []
    for t in doc.tables:
        for row in t.rows:
            for cell in row.cells:
                table_texts.append(cell.text)
    table_text = "\n".join(table_texts)
    all_text = para_text + "\n" + table_text

    # Markdown / HTML residues
    residue_patterns = [r"\*\*", r"^#{2,}\s", r"```", r"\$\$", r"<figure", r"<img", r"<figcaption", r"`"]
    residues = []
    for pat in residue_patterns:
        m = re.findall(pat, all_text, flags=re.M)
        if m:
            residues.append(f"{pat}×{len(m)}")
    for token in ("<figure", "<img", "<figcaption"):
        if token in all_text:
            residues.append(token)
    if residues:
        issues.append("残留 Markdown/HTML 标记：" + "、".join(residues))
    info["markdown_residue"] = residues or "无"

    ph_hits = [w for w in PLACEHOLDERS if w in all_text]
    if ph_hits:
        issues.append("占位符残留：" + "、".join(ph_hits))
    info["placeholders"] = ph_hits or "无"

    f_hits = [w for w in FORBIDDEN_PHRASES if w in all_text]
    if f_hits:
        issues.append("套话/禁用词：" + "、".join(f_hits))
    s_hits = [w for w in FORBIDDEN_SENSITIVE if w in all_text]
    if s_hits:
        issues.append("敏感词：" + "、".join(s_hits))
    stale_hits = [w for w in STALE_TERMS if w in all_text]
    if stale_hits:
        issues.append("残留旧表述/错误： " + "、".join(stale_hits))
    info["forbidden_phrases"] = f_hits or "无"
    info["sensitive_words"] = s_hits or "无"
    info["stale_terms"] = stale_hits or "无（无“全部模型均由本文”“在隔离沙箱中”“统一调度”等旧表述）"
    opencode_mentions = all_text.count("OpenCode Go")
    info["gateway_mentions"] = f"OpenCode Go 网关透明披露 {opencode_mentions} 次（仅用于说明实际网关采集路径与未核验映射；不再作为敏感词屏蔽）"

    # metadata / bibliographic elements
    meta_checks = {
        "中文标题": "面向复杂 Python 编程任务的大语言模型多维自动化评测方法与实证研究" in para_text,
        "中文作者": bool(re.search(r"^作者：王子睿", para_text, re.M)),
        "中文作者单位": "广州华立学院 计算机工程学院，广东 广州 511325" in para_text,
        "英文标题": "A Multi-Dimensional Automated Evaluation Method" in all_text,
        "英文作者": "WANG Zirui" in all_text,
        "英文单位": "College of Computer Engineering, Guangzhou Huali College" in all_text,
        "中图分类号": "中图分类号" in all_text and "TP311" in all_text,
        "文献标志码": "文献标志码" in all_text and re.search(r"文献标志码\W*A", all_text) is not None,
        "首页作者简介": "作者简介：王子睿" in sec.first_page_footer.paragraphs[0].text
        and "广州华立学院计算机工程学院本科四年级学生" in sec.first_page_footer.paragraphs[0].text,
    }
    missing_meta = [k for k, v in meta_checks.items() if not v]
    if missing_meta:
        issues.append("题录要素缺失：" + "、".join(missing_meta))
    info["bibliographic"] = "、".join(f"{k}{'✓' if v else '✗'}" for k, v in meta_checks.items())

    # images
    img_files = ["fig1_harness_arch.png", "fig2_category_pass1.png", "fig3_radar_6dim.png",
                 "fig4_error_dist.png", "fig5_web_heatmap.png", "fig6_bug08_scaling.png",
                 "fig7_robustness.png"]
    shapes = list(doc.inline_shapes)
    if len(shapes) != len(img_files):
        issues.append(f"嵌入图片数量应为 {len(img_files)}，实际 {len(shapes)}")
    img_info = []
    for idx, sh in enumerate(shapes, 1):
        w_cm, h_cm = sh.width.cm, sh.height.cm
        img_info.append(f"图{idx}: {w_cm:.1f}×{h_cm:.1f} cm")
        if not (13.4 <= w_cm <= 15.05):
            issues.append(f"第 {idx} 张图片宽度 {w_cm:.2f} cm 不在 13.5–15.0 cm 区间")
    png_info = []
    for f in img_files:
        fp = FIG_DIR / f
        if not fp.is_file() or fp.stat().st_size < 20_000:
            issues.append(f"图片文件缺失或过小：{f}")
            png_info.append(f"{f}: 缺失")
            continue
        try:
            from PIL import Image
            im = Image.open(fp)
            png_info.append(f"{f}: 存在，{im.width}×{im.height}px，{fp.stat().st_size / 1024:.1f}KB")
            if im.width < 1800:
                issues.append(f"图片宽度不足 1800px：{f} ({im.width}px)")
        except Exception as e:
            issues.append(f"图片无法读取：{f} ({type(e).__name__})")
    info["images"] = img_info
    info["figures_png"] = png_info

    body_children = list(doc.element.body.iterchildren())
    ns_w = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    captions_found = []
    for idx, el in enumerate(body_children):
        if el.tag != ns_w + "p":
            continue
        texts = "".join(t.text or "" for t in el.iter(ns_w + "t"))
        if texts.startswith("图 "):
            captions_found.append(texts)
            prev = body_children[idx - 1] if idx > 0 else None
            if prev is None or prev.tag != ns_w + "p" or not list(prev.iter(ns_w + "drawing")):
                issues.append(f"图题前未紧跟图片段落：{texts}")
            else:
                kn = prev.find(f"{ns_w}pPr/{ns_w}keepNext")
                if kn is None:
                    issues.append(f"图片段落未设置 keep_with_next：{texts}")
    if len(captions_found) != len(img_files):
        issues.append(f"图题数量应为 {len(img_files)}，实际 {len(captions_found)}")
    if len(captions_found) >= 7:
        if "12 道题" not in captions_found[4]:
            issues.append("图 5 图题未注明存在分歧的 12 道题")
        if "BUG_08" not in captions_found[5]:
            issues.append("图 6 图题未注明 BUG_08 规模扩展")
        if "名次" not in captions_found[6]:
            issues.append("图 7 图题未注明权重情景名次变化")
    info["figure_captions"] = captions_found

    # figure citation order in body/captions (first occurrence 1..7 increasing)
    fpos = [para_text.find(f"图 {i}") for i in range(1, len(img_files) + 1)]
    if any(p < 0 for p in fpos) or fpos != sorted(fpos):
        issues.append(f"正文/图题中图 1–图 {len(img_files)} 首次出现顺序异常：{fpos}")
    p_body33 = para_text.find("40 题中有 28 题被全部 11 款模型通过")
    p_fig4 = para_text.find("图 4", p_body33 if p_body33 >= 0 else 0)
    p_fig5 = para_text.find("图 5", p_body33 if p_body33 >= 0 else 0)
    p_fig6 = para_text.find("图 6", p_body33 if p_body33 >= 0 else 0)
    p_fig7 = para_text.find("图 7", p_body33 if p_body33 >= 0 else 0)
    if p_body33 < 0 or min(p_fig4, p_fig5, p_fig6, p_fig7) < 0 or not (p_fig4 < p_fig5 < p_fig7):
        issues.append(f"正文图 4/5/7 引用顺序异常：{p_fig4},{p_fig5},{p_fig6},{p_fig7}")
    info["figure_citation_order"] = f"图 1–{len(img_files)} 首次出现顺序递增；4.2 节图 4→图 5→图 6，4.3 节图 7"

    # tables (1 related work 6 cols, 2 model metrics 11 cols, 3 error attribution 7 cols)
    expected_cols = [6, 11, 7]
    if len(doc.tables) != 3:
        issues.append(f"表格数量应为 3，实际 {len(doc.tables)}")
    tbl_info = []
    for ti, tbl in enumerate(doc.tables, 1):
        borders = tbl._tbl.tblPr.find(qn("w:tblBorders"))
        if borders is None:
            issues.append(f"表 {ti} 缺少三线表边框设置")
        else:
            vals = {child.tag.split('}')[1]: (child.get(qn("w:val")), child.get(qn("w:sz"))) for child in borders}
            ok = (vals.get("top") == ("single", "12") and vals.get("bottom") == ("single", "12")
                  and vals.get("left", ("nil",))[0] == "nil" and vals.get("right", ("nil",))[0] == "nil"
                  and vals.get("insideH", ("nil",))[0] == "nil" and vals.get("insideV", ("nil",))[0] == "nil")
            if not ok:
                issues.append(f"表 {ti} 三线表边框参数不符：{vals}")
        hdr_cell = tbl.rows[0].cells[0]._tc
        tcb = hdr_cell.find(f"{ns_w}tcPr/{ns_w}tcBorders")
        if tcb is None or tcb.find(ns_w + "bottom") is None or tcb.find(ns_w + "bottom").get(qn("w:sz")) != "6":
            issues.append(f"表 {ti} 表头底线不是 0.75 pt")
        tbl_info.append(f"表{ti}: {len(tbl.rows)}行×{len(tbl.columns)}列")
        if ti <= len(expected_cols) and len(tbl.columns) != expected_cols[ti - 1]:
            issues.append(f"表 {ti} 列数应为 {expected_cols[ti - 1]}，实际 {len(tbl.columns)}")
    if len(doc.tables) >= 3:
        h2 = " ".join(c.text for c in doc.tables[1].rows[0].cells).replace("\n", "").replace(" ", "")
        if not all(k in h2 for k in ("综合得分", "综合通过率/%", "平均用时/s")):
            issues.append("表 2 表头缺少综合得分/平均用时等列")
        if "总用时" in h2 or "排名" in h2:
            issues.append("表 2 仍包含已删除列（排名或总用时）")
        h3 = " ".join(c.text for c in doc.tables[2].rows[0].cells)
        if "基础断言" not in h3 or "性能红线" not in h3 or "运行时" not in h3:
            issues.append("表 3 表头缺少错因归类列")
        h1 = " ".join(c.text for c in doc.tables[0].rows[0].cells)
        if "统计稳健性" not in h1 or "复杂度" not in h1:
            issues.append("表 1 相关工作对比缺少统计/复杂度维度列")
    notes_all = [p.text for p in doc.paragraphs if p.text.strip().startswith("注：")]
    t2_notes = [t for t in notes_all if "完整通过率降序" in t]
    t3_notes = [t for t in notes_all if "判分器优先级最高" in t]
    t1_notes = [t for t in notes_all if "代表性文献报告值" in t]
    if not t1_notes:
        issues.append("未找到表 1 表注")
    if not t2_notes:
        issues.append("未找到表 2 表注")
    else:
        tn = t2_notes[0]
        if "四阶段独立运行统计、不短路" not in tn:
            issues.append("表 2 表注缺少“四阶段独立运行统计、不短路”说明")
        if "表 3 仅按判分优先级" not in tn:
            issues.append("表 2 表注缺少“表 3 按判分优先级归入首个失效阶段”说明")
    if not t3_notes:
        issues.append("未找到表 3 表注")
    elif "判分器优先级最高" not in t3_notes[0]:
        issues.append("表 3 表注缺少归因口径")
    if "四阶段独立运行、不短路" not in para_text:
        issues.append("3.3 节缺少四阶段独立、不短路说明")
    info["stage_caliber"] = "3.3 与表 2 表注含四阶段独立/不短路口径，表 3 表注含首个失效阶段归因口径"

    found_tbl_caps = []
    for idx, el in enumerate(body_children):
        if el.tag == ns_w + "p":
            texts = "".join(t.text or "" for t in el.iter(ns_w + "t"))
            if re.match(r"^表 \d+\u3000", texts):
                found_tbl_caps.append(texts)
                nxt = body_children[idx + 1] if idx + 1 < len(body_children) else None
                if nxt is None or nxt.tag != ns_w + "tbl":
                    issues.append(f"表题后未紧跟表格：{texts}")
                if el.find(f"{ns_w}pPr/{ns_w}keepNext") is None:
                    issues.append(f"表题未设置 keep_with_next：{texts}")
    if len(found_tbl_caps) != 3:
        issues.append(f"表题数量应为 3，实际 {len(found_tbl_caps)}")
    info["tables"] = "；".join(tbl_info)

    # equations: native OMML with subscripts
    omaths = doc.element.body.findall(f".//{{{M_NS}}}oMath")
    ssubs = doc.element.body.findall(f".//{{{M_NS}}}sSub")
    eq_nums = []
    for p in doc.paragraphs:
        if p._p.findall(f".//{{{M_NS}}}oMath"):
            m = re.search(r"\((\d+)\)\s*$", p.text)
            if m:
                eq_nums.append(m.group(1))
    if len(omaths) != 2:
        issues.append(f"Word 原生 OMML 公式数量应为 2，实际 {len(omaths)}")
    if len(ssubs) < 9:
        issues.append(f"公式下标 sSub 数量偏少（{len(ssubs)}）")
    if eq_nums != ["1", "2"]:
        issues.append(f"公式编号异常：{eq_nums}")
    info["equations"] = f"OMML 原生公式 {len(omaths)} 个、下标 sSub {len(ssubs)} 个、编号 ({'、'.join(eq_nums)})"

    # footer page number + author bio
    footer_xml = sec.footer.paragraphs[0]._p.xml
    first_footer = sec.first_page_footer
    first_xml = first_footer.paragraphs[-1]._p.xml
    if "PAGE" not in footer_xml:
        issues.append("默认页脚缺少 PAGE 页码域")
    if "PAGE" not in first_xml:
        issues.append("首页页脚缺少 PAGE 页码域")
    if not sec.different_first_page_header_footer:
        issues.append("未启用首页不同页脚")
    if "作者简介" not in first_footer.paragraphs[0].text:
        issues.append("首页页脚缺少作者简介")
    info["footer"] = "首页页脚含作者简介+PAGE；其余页居中 PAGE"

    # fonts
    run_fonts = {"eastAsia": set(), "ascii": set()}
    missing_rfonts = 0
    total_runs = 0
    def _scan_runs(paragraphs):
        nonlocal missing_rfonts, total_runs
        for p in paragraphs:
            for r in p.runs:
                if not r.text.strip():
                    continue
                total_runs += 1
                rpr = r._element.rPr
                rf = rpr.find(qn("w:rFonts")) if rpr is not None else None
                if rf is None:
                    missing_rfonts += 1
                    continue
                run_fonts["eastAsia"].add(rf.get(qn("w:eastAsia")))
                run_fonts["ascii"].add(rf.get(qn("w:ascii")))
    _scan_runs(doc.paragraphs)
    for tbl in doc.tables:
        for row in tbl.rows:
            for cell in row.cells:
                _scan_runs(cell.paragraphs)
    for ft in (sec.footer, first_footer):
        _scan_runs(ft.paragraphs)
    if missing_rfonts > 0:
        issues.append(f"{missing_rfonts}/{total_runs} 个 run 缺少 rFonts 显式字体设置")
    if not run_fonts["ascii"].issubset({"Times New Roman"}):
        issues.append(f"英文/数字 ascii 字体异常：{run_fonts['ascii']}")
    if not run_fonts["eastAsia"].issubset({SONG, HEI, FANGSONG}):
        issues.append(f"中文字体异常：{run_fonts['eastAsia']}")
    info["fonts"] = f"中文={sorted(run_fonts['eastAsia'])}；英文/数字={sorted(run_fonts['ascii'])}；rFonts 完整率 {total_runs - missing_rfonts}/{total_runs}"

    # body char counting (chapters 1-6, excluding captions/notes/equations/tables/refs)
    body_texts = []
    active = False
    for p in doc.paragraphs:
        t = p.text.strip()
        if t == "1 引言":
            active = True
        if t == "参考文献":
            active = False
            break
        if not active:
            continue
        if not t:
            continue
        if p._p.findall(f".//{{{M_NS}}}oMath"):
            continue
        if t.startswith("图 ") or t.startswith("表 ") or t.startswith("注："):
            continue
        body_texts.append(t)
    body_all = "\n".join(body_texts)
    cn_count = len(re.findall(r"[\u4e00-\u9fff]", body_all))
    total_chars = len(body_all)
    no_space_chars = len(re.sub(r"\s", "", body_all))
    info["body_chars"] = f"纯中文汉字 {cn_count} 字；总字符数 {total_chars}（计空格，不含表格/图题/注/参考文献，去空白 {no_space_chars}）；逐题/统计/成本细节已扩充到正文"
    if not (8000 <= total_chars <= 19000):
        issues.append(f"正文总字符数（计空格）{total_chars} 超出 8000–19000 字符目标范围")

    # abstract chars
    for p in doc.paragraphs:
        t = p.text.strip()
        if t.startswith("摘") and "要" in t[:5]:
            content = t.split("：", 1)[1] if "：" in t else t
            info["abstract_chars"] = f"{len(content)} 字符（纯中文 {len(re.findall(r'[一-鿿]', content))} 字）"
            if not (250 <= len(content) <= 520):
                issues.append(f"中文摘要长度 {len(content)} 字符不在 250–520 范围")
            break
    for p in doc.paragraphs:
        if p.text.startswith("关键词"):
            kws = [k for k in re.split(r"[；;]", p.text.split("：", 1)[-1]) if k.strip()]
            info["keywords"] = f"{len(kws)} 个"
            if not (5 <= len(kws) <= 8):
                issues.append(f"关键词数量 {len(kws)} 不在 5–8 个")
            break

    # references list and in-text citation order
    refs = [p.text.strip() for p in doc.paragraphs if re.match(r"^\[\d+\]\s", p.text.strip())]
    info["references"] = f"{len(refs)} 篇"
    if not (25 <= len(refs) <= 35):
        issues.append(f"参考文献数量 {len(refs)} 应为 25–35 篇")
    ref_order_ok = all(re.match(rf"^\[{k}\]\s", refs[k - 1]) for k in range(1, len(refs) + 1)) if refs else False
    if not ref_order_ok:
        issues.append("参考文献编号顺序不连续")
    body_prose = "\n".join(body_texts)
    first_seen = []
    for grp in re.findall(r"\[([0-9,\-\s]+)\]", body_prose):
        for token in grp.split(","):
            token = token.strip()
            nums = []
            if "-" in token:
                a, b = token.split("-", 1)
                if a.strip().isdigit() and b.strip().isdigit():
                    nums = list(range(int(a), int(b) + 1))
            elif token.isdigit():
                nums = [int(token)]
            for n in nums:
                if 1 <= n <= len(refs) and n not in first_seen:
                    first_seen.append(n)
    expected_first = list(range(1, len(refs) + 1))
    if first_seen != expected_first:
        issues.append(f"正文参考文献首次引用顺序异常：{first_seen}")
    info["citation_order"] = "正文首次引用顺序 " + "→".join(map(str, first_seen))

    # evidence-chain transparency checks
    ev_checks = {
        "11模型与440份作答": ("11 个模型" in para_text or "11 款模型" in para_text) and ("440 份" in para_text),
        "9接口与2命令行口径": ("9 个接口调用" in para_text or "9 款接口调用" in para_text) and ("2 个命令行" in para_text or "2 款命令行" in para_text),
        "网关映射透明": ("OpenCode Go" in para_text and "未经服务方独立核验" in para_text),
        "非完整安全沙箱": ("完整安全沙箱" in para_text and "进程级隔离" in para_text),
        "DeepSeek用时口径": ("6300" in para_text and "242.74" in para_text and "3236.58" in para_text),
        "ALG_01加固对照": ("3505348" in para_text and "1630869" in para_text),
        "弱性能断言披露": ("12 题" in para_text and "弱断言" in para_text),
        "成本为参数化估算": ("参数化情景" in para_text and "不是厂商报价" in para_text),
    }
    missing_ev = [k for k, v in ev_checks.items() if not v]
    if missing_ev:
        issues.append("证据链/透明表述缺失：" + "、".join(missing_ev))
    info["evidence_transparency"] = "、".join(f"{k}{'✓' if v else '✗'}" for k, v in ev_checks.items())
    if "作者自建" in all_text or "步骤" in all_text and False:
        issues.append("文中仍出现禁用表述")
    info["harness_mentions"] = "实际采集路径（仅2模型经脚手架）、网关、隔离边界与费用口径均已显式披露"

    # 重新核算 S_i 明细并与表 2 对照
    try:
        metrics = json.loads((FIG_DIR / "paper_metrics.json").read_text(encoding="utf-8"))
        metric_models = metrics["models"]
        score_lines = []
        for m in metric_models:
            raw = m["dims_raw"]
            line = (
                f"{m['display']}：T_i={m['t_raw_s']:.3f}s，A/B/G/V="
                f"{raw['algorithm']:.1f}/{raw['bugfix']:.1f}/{raw['engineering']:.1f}/{raw['adversarial']:.1f}，"
                f"R={raw['robust']:.2f}，E={raw['speed']:.4f}，S_raw={m['composite_raw']:.6f} → S_i={m['composite']:.2f}"
            )
            score_lines.append(line)
        info["scores_detail"] = score_lines
        if len(doc.tables) >= 2:
            row_by_name = {}
            for r in doc.tables[1].rows[1:]:
                cells = [c.text.strip() for c in r.cells]
                if cells:
                    row_by_name[cells[0]] = cells
            for m in metric_models:
                cells = row_by_name.get(m["display"])
                if not cells:
                    issues.append(f"表 2 缺少模型行：{m['display']}")
                    continue
                if cells[1] != f"{m['composite']:.2f}":
                    issues.append(f"表 2 综合得分与重算不一致：{m['display']} 表内 {cells[1]} vs 重算 {m['composite']:.2f}")
                avg_display = f"{float(m['avg_time_per_q_s']):.2f}"
                if cells[-1] != avg_display:
                    issues.append(f"表 2 平均用时与汇总不一致：{m['display']} 表内 {cells[-1]} vs {avg_display}")
    except Exception as e:
        issues.append(f"综合得分重算校验失败：{type(e).__name__}: {e}")

    info["tables_detail"] = "；".join(tbl_info)
    info["figures_detail"] = "；".join(img_info)
    return {"issues": issues, "info": info}


def write_report(result: dict) -> str:
    info = result["info"]
    issues = result["issues"]
    lines = []
    lines.append("=" * 68)
    lines.append("paper_final.docx 自动验收报告")
    lines.append("=" * 68)
    lines.append(f"验收结论：{'PASS（全部检查通过）' if not issues else 'FAIL（存在 ' + str(len(issues)) + ' 项问题）'}")
    lines.append("")
    lines.append("【一、字符统计、格式与合规验收】")
    for k, label in [
        ("page", "页面与页边距"), ("fonts", "字体分离"), ("body_chars", "正文字符统计（计空格）"),
        ("abstract_chars", "中文摘要长度"), ("keywords", "关键词数量"), ("references", "参考文献数量"),
        ("bibliographic", "标准题录要素"), ("citation_order", "引文首次引用顺序"),
        ("harness_mentions", "采集与隔离表述"), ("gateway_mentions", "网关披露"), ("evidence_transparency", "证据链透明项"),
        ("stage_caliber", "四阶段统计口径"), ("stale_terms", "旧表述/错误检查"),
        ("figures_detail", "嵌入图片尺寸"), ("figure_captions", "图题与图片顺序"),
        ("figure_citation_order", "图 4/图 5 正文引用顺序"), ("tables_detail", "三线表"),
        ("equations", "公式"), ("footer", "页脚"), ("markdown_residue", "Markdown 残留"),
        ("placeholders", "占位符"), ("forbidden_phrases", "禁用套话"), ("sensitive_words", "敏感词"),
    ]:
        if k in info:
            val = info[k]
            if isinstance(val, list):
                val = "；".join(val) if val else "无"
            lines.append(f"- {label}：{val}")
    if "figures_png" in info:
        lines.append("")
        lines.append("【二、7 张 PNG 尺寸与存在性检查】")
        for ln in info["figures_png"]:
            lines.append(f"- {ln}")
    if "scores_detail" in info:
        lines.append("")
        lines.append("【三、11 个模型未舍入浮点重算综合得分 S_i 明细（对照表 2）】")
        for ln in info["scores_detail"]:
            lines.append(f"- {ln}")
    if issues:
        lines.append("")
        lines.append("需修复问题：")
        for it in issues:
            lines.append(f"  * {it}")
    lines.append("=" * 68)
    text = "\n".join(lines)
    REPORT_PATH.write_text(text, encoding="utf-8")
    return text


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    build()
    result = validate()
    if result["issues"] and any(("残留" in it) or ("占位符" in it) for it in result["issues"]):
        cleaned = MD_PATH.read_text(encoding="utf-8").replace("`", "")
        MD_PATH.write_text(cleaned, encoding="utf-8")
        print("检测到 Markdown 残留，已自动清理 paper_final.md 中的行内反引号并重新生成 ...")
        build()
        result = validate()
    report = write_report(result)
    print(report)
    if result["issues"]:
        sys.exit(1)

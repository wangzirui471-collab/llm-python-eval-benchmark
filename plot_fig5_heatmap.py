# -*- coding: utf-8 -*-
"""图 5：存在分歧的 11 道题 × 8 模型紧凑通关热力矩阵（Matplotlib，300 DPI，白底高对比）。"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm
from matplotlib.patches import FancyBboxPatch, Patch
from PIL import Image

ROOT = Path(__file__).resolve().parent
FIG_DIR = ROOT / "paper_figures"
OUT = FIG_DIR / "fig5_web_heatmap.png"
LOG = FIG_DIR / "fig5_capture_log.txt"

def pick_cjk_font() -> str:
    candidates = ["Microsoft YaHei", "SimHei", "Noto Sans CJK SC", "Source Han Sans SC", "WenQuanYi Zen Hei"]
    available = {f.name for f in fm.fontManager.ttflist}
    for name in candidates:
        if name in available:
            return name
    return "DejaVu Sans"

CJK = pick_cjk_font()
plt.rcParams.update({
    "font.sans-serif": [CJK, "DejaVu Sans"],
    "font.family": "sans-serif",
    "axes.unicode_minus": False,
    "figure.facecolor": "white",
    "savefig.facecolor": "white",
    "savefig.dpi": 300,
})

summary = json.loads((ROOT / "outputs" / "eval_summary.json").read_text(encoding="utf-8"))
questions = summary["questions"]
order = [
    "gpt_6_3_astra_max", "gemini_4_neon_xhigh", "minimax_m4_max", "kimi_k3_1_pro",
    "hunyuan_4", "deepseek_v4_1_flash_1214_max", "glm_5_4", "step_5_max",
]
label2line = {
    "gpt_6_3_astra_max": "GPT-6.3\nAstra",
    "gemini_4_neon_xhigh": "Gemini 4\nNeon",
    "minimax_m4_max": "MiniMax-\nM4",
    "kimi_k3_1_pro": "Kimi K3.1\nPro",
    "hunyuan_4": "Hunyuan 4",
    "deepseek_v4_1_flash_1214_max": "DeepSeek-\nV4.1-Flash",
    "glm_5_4": "GLM-5.4",
    "step_5_max": "Step-5",
}
questions_map = {q["id"]: q for q in questions}
rows = []
for q in questions:
    statuses = [summary["matrix"].get(q["id"], {}).get(m, {}).get("status", "pending") for m in order]
    if any(s != "pass" for s in statuses):
        rows.append((q, statuses))
assert len(rows) == 11, f"存在分歧题目数量应为 11，实际 {len(rows)}"

style = {
    "pass": ("#DCEFE2", "#7FAF86", "#1B5E20", "✓"),
    "partial": ("#FCEBD1", "#D8A657", "#8A5200", "△"),
    "fail": ("#F7D9D9", "#D08C8C", "#9B1C1C", "✗"),
    "pending": ("#E5E7EB", "#9CA3AF", "#4B5563", "·"),
}

fig, ax = plt.subplots(figsize=(9.8, 5.7))
fig.subplots_adjust(left=0.325, right=0.985, top=0.855, bottom=0.165)
ax.set_xlim(0, len(order))
ax.set_ylim(len(rows), -1.05)
ax.axis("off")

for j, mid in enumerate(order):
    ax.text(j + 0.5, -0.42, label2line[mid], ha="center", va="center", fontsize=8.6,
            fontweight="bold", color="#1F2937", linespacing=1.12)

for i, (q, statuses) in enumerate(rows):
    row_label = f"{q['id']}  {q['title']}"
    ax.text(-0.14, i + 0.5, row_label, ha="right", va="center", fontsize=9.5, color="#111827")
    for j, st in enumerate(statuses):
        face, edge, fg, sym = style.get(st, style["pending"])
        rect = FancyBboxPatch((j + 0.055, i + 0.11), 0.89, 0.78,
                              boxstyle="round,pad=0,rounding_size=0.10",
                              linewidth=1.0, edgecolor=edge, facecolor=face, zorder=2)
        ax.add_patch(rect)
        ax.text(j + 0.5, i + 0.5, sym, ha="center", va="center", fontsize=15,
                fontweight="bold", color=fg, zorder=3, fontfamily="DejaVu Sans")

# 标题
fig.text(0.018, 0.955, f"存在分歧的 {len(rows)} 道题通关热力矩阵（{len(rows)} 道题 × {len(order)} 模型）",
         fontsize=12.8, fontweight="bold", color="#111827", ha="left", va="top")

# 底部图例：色块 + 符号（DejaVu Sans）+ 中文标签
def draw_legend_item(x0: float, st: str, text: str) -> None:
    face, edge, fg, sym = style[st]
    box = FancyBboxPatch((x0, 0.066), 0.024, 0.042, boxstyle="round,pad=0,rounding_size=0.006",
                         transform=fig.transFigure, facecolor=face, edgecolor=edge, linewidth=0.9,
                         figure=fig, zorder=5)
    fig.add_artist(box)
    fig.text(x0 + 0.012, 0.087, sym, ha="center", va="center", fontsize=12.5, fontweight="bold",
             color=fg, fontfamily="DejaVu Sans", zorder=6)
    fig.text(x0 + 0.031, 0.087, text, ha="left", va="center", fontsize=9.3, color="#111827", zorder=6)

draw_legend_item(0.430, "pass", "全部通过")
draw_legend_item(0.555, "partial", "部分通过")
draw_legend_item(0.680, "fail", "未通过")
fig.text(0.655, 0.022, "注：仅展示存在结果分歧的 11 道题；完整 40 题矩阵见公开展示页。",
         ha="center", va="bottom", fontsize=8.4, color="#4B5563")

fig.savefig(OUT, dpi=300, facecolor="white")
plt.close(fig)
im = Image.open(OUT)
info = {
    "method": "matplotlib-heatmap",
    "output": str(OUT.name),
    "rows": len(rows),
    "cols": len(order),
    "final_size": list(im.size),
    "aspect": round(im.width / im.height, 3),
    "dpi_metadata": list(round(float(v)) for v in im.info.get("dpi", (300, 300))),
    "row_ids": [q["id"] for q, _ in rows],
    "models": order,
}
LOG.write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps(info, ensure_ascii=False, indent=2))

# -*- coding: utf-8 -*-
"""图 5：存在分歧的 12 道题 × 11 模型高清通关热力矩阵（300 DPI，白底高对比）。"""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm
from matplotlib.patches import FancyBboxPatch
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
    "gpt_6_3_astra_max",
    "gemini_helium_xhigh",
    "gemini_4_neon_xhigh",
    "kimi_k3_2_flash",
    "minimax_m4_max",
    "kimi_k3_1_pro",
    "hunyuan_4",
    "deepseek_v4_1_flash_1214_max",
    "hy4_1_flash",
    "glm_5_4",
    "step_5_max",
]
label2line = {
    "gpt_6_3_astra_max": "GPT-6.3\nAstra",
    "gemini_helium_xhigh": "gemini\nhelium",
    "gemini_4_neon_xhigh": "Gemini 4\nNeon",
    "kimi_k3_2_flash": "kimi-K3.2\nflash",
    "minimax_m4_max": "MiniMax\nM4",
    "kimi_k3_1_pro": "Kimi K3.1\nPro",
    "hunyuan_4": "Hunyuan\n4",
    "deepseek_v4_1_flash_1214_max": "DeepSeek\nV4.1-Flash",
    "hy4_1_flash": "hy4.1\nflash",
    "glm_5_4": "GLM-5.4",
    "step_5_max": "Step-5",
}

rows = []
for q in questions:
    cells = [summary["matrix"].get(q["id"], {}).get(m, {}) for m in order]
    if any(c.get("status") != "pass" for c in cells):
        rows.append((q, cells))

style = {
    "pass": ("#DCFCE7", "#86EFAC", "#166534", "✓"),
    "perf_failed": ("#DBEAFE", "#93C5FD", "#1E40AF", "超"),
    "edge_failed": ("#FFEDD5", "#FDBA74", "#9A3412", "边"),
    "runtime_error": ("#F3E8FF", "#D8B4FE", "#6B21A8", "异"),
    "assertion_failed": ("#FEE2E2", "#FCA5A5", "#991B1B", "✗"),
}

fig, ax = plt.subplots(figsize=(11.6, 6.2))
fig.subplots_adjust(left=0.275, right=0.985, top=0.855, bottom=0.165)
ax.set_xlim(0, len(order))
ax.set_ylim(len(rows), -1.15)
ax.axis("off")

for j, mid in enumerate(order):
    ax.text(j + 0.5, -0.48, label2line[mid], ha="center", va="center", fontsize=8.0,
            fontweight="bold", color="#1F2937", linespacing=1.15)

for i, (q, cells) in enumerate(rows):
    row_label = f"{q['id']}  {q['title']}"
    ax.text(-0.14, i + 0.5, row_label, ha="right", va="center", fontsize=9.0, color="#111827")
    for j, c in enumerate(cells):
        st = c.get("status")
        key = "pass" if st == "pass" else (c.get("error_type") or "assertion_failed")
        face, edge, fg, sym = style.get(key, style["assertion_failed"])
        rect = FancyBboxPatch((j + 0.06, i + 0.11), 0.88, 0.78,
                              boxstyle="round,pad=0,rounding_size=0.10",
                              linewidth=0.95, edgecolor=edge, facecolor=face, zorder=2)
        ax.add_patch(rect)
        is_ascii = sym in ("✓", "✗")
        ax.text(j + 0.5, i + 0.5, sym, ha="center", va="center",
                fontsize=13.5 if is_ascii else 10.5,
                fontweight="bold", color=fg, zorder=3,
                fontfamily="DejaVu Sans" if is_ascii else CJK)

fig.text(0.018, 0.955, f"存在分歧的 {len(rows)} 道题通关热力矩阵（{len(rows)} 道题 × {len(order)} 款模型）",
         fontsize=12.6, fontweight="bold", color="#111827", ha="left", va="top")


def draw_legend(x0: float, key: str, text: str) -> None:
    face, edge, fg, sym = style[key]
    box = FancyBboxPatch((x0, 0.066), 0.022, 0.042, boxstyle="round,pad=0,rounding_size=0.006",
                         transform=fig.transFigure, facecolor=face, edgecolor=edge, linewidth=0.9,
                         figure=fig, zorder=5)
    fig.add_artist(box)
    is_ascii = sym in ("✓", "✗")
    fig.text(x0 + 0.011, 0.087, sym, ha="center", va="center",
             fontsize=11.5 if is_ascii else 9.2, fontweight="bold",
             color=fg, fontfamily="DejaVu Sans" if is_ascii else CJK, zorder=6)
    fig.text(x0 + 0.028, 0.087, text, ha="left", va="center", fontsize=8.9, color="#111827", zorder=6)


draw_legend(0.245, "pass", "完整通过")
draw_legend(0.375, "perf_failed", "性能超时")
draw_legend(0.505, "edge_failed", "边界失败")
draw_legend(0.635, "runtime_error", "运行异常")
draw_legend(0.765, "assertion_failed", "基础断言失败")

fig.text(0.56, 0.020, "注：其余 28 道题全部 11 款模型满分通过；完整 40 题交互矩阵及源码对照见在线展示站点。",
         ha="center", va="bottom", fontsize=8.3, color="#4B5563")

fig.savefig(OUT, dpi=300, facecolor="white")
plt.close(fig)
im = Image.open(OUT)
info = {
    "method": "matplotlib-heatmap-11models",
    "output": str(OUT.name),
    "rows": len(rows),
    "cols": len(order),
    "final_size": list(im.size),
    "row_ids": [q["id"] for q, _ in rows],
    "models": order,
}
LOG.write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps(info, ensure_ascii=False, indent=2))

# -*- coding: utf-8 -*-
"""图 7：通过率 Wilson 95% 区间与评分权重情景下的排名变化（数据来自 stats_analysis.json）。"""
from __future__ import annotations
import json, os
from pathlib import Path

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager as fm

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)
stats = json.loads(Path("reports/data/stats_analysis.json").read_text(encoding="utf-8"))
metrics = json.loads(Path("paper_figures/paper_metrics.json").read_text(encoding="utf-8"))

ORDER = [m["id"] for m in sorted(metrics["models"], key=lambda x: (-x["pass_rate"], -x["composite"], x["id"]))]
DISP = {m["id"]: m["display"] for m in metrics["models"]}
COLORS = {
    "gpt_6_3_astra_max": "#2F4B7C", "gemini_4_neon_xhigh": "#4C78A8", "minimax_m4_max": "#4F8A80",
    "kimi_k3_1_pro": "#C0853F", "hunyuan_4": "#8064A2", "deepseek_v4_1_flash_1214_max": "#3E6B52",
    "glm_5_4": "#A65A5A", "step_5_max": "#6B7280",
}
cjk = "Microsoft YaHei"
avail = {f.name for f in fm.fontManager.ttflist}
for cand in ["Microsoft YaHei", "SimHei", "Noto Sans CJK SC"]:
    if cand in avail:
        cjk = cand; break
plt.rcParams.update({"font.sans-serif": [cjk, "DejaVu Sans"], "font.family": "sans-serif",
                     "axes.unicode_minus": False, "savefig.dpi": 300, "figure.facecolor": "white"})

fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.6, 4.9), gridspec_kw={"width_ratios": [1.0, 1.45]})

# (a) Wilson CI forest
y = np.arange(len(ORDER))
for yi, mid in zip(y, ORDER):
    r = stats["models"][mid]
    lo, hi = r["wilson_lo"], r["wilson_hi"]
    ax1.plot([lo, hi], [yi, yi], color=COLORS[mid], linewidth=2.2, solid_capstyle="round", zorder=2)
    ax1.scatter([r["pass_rate"]], [yi], color=COLORS[mid], s=42, zorder=3, edgecolors="white", linewidths=0.8)
    ax1.text(hi + 1.0, yi, f"{r['pass_rate']:.1f}%  [{lo:.1f}, {hi:.1f}]", va="center", fontsize=7.4, color="#374151")
ax1.set_yticks(y)
ax1.set_yticklabels([DISP[m] for m in ORDER], fontsize=8.9)
ax1.invert_yaxis()
ax1.set_xlim(70, 123)
ax1.set_xticks([70, 80, 90, 100])
ax1.set_xlabel("Pass@1 / %（点：观测值；横线：Wilson 95% 置信区间）", fontsize=8.9)
ax1.set_title("（a）通过率与 Wilson 95% 区间（n=40 题）", fontsize=10.2, fontweight="bold", loc="left")
ax1.grid(axis="x", linestyle="--", linewidth=0.5, color="#D1D5DB", alpha=0.8, zorder=0)
ax1.set_axisbelow(True)
for sp in ("top", "right"):
    ax1.spines[sp].set_visible(False)
ax1.tick_params(axis="y", length=0)
ax1.set_ylim(len(ORDER) - 0.35, -0.65)

# (b) weight scenario rank heatmap
scen = stats["weight_scenarios"]
short_names = {
    "论文基准权重 0.20×4+0.12+0.08": "基准\n权重",
    "六维等权 1/6": "六维\n等权",
    "四类等权 + 稳健0.15 + 效率0.05": "稳健\n0.15",
    "不计用时（效率权重0）": "不计\n效率",
    "强化稳健性（0.20+0.08）": "强化\n稳健",
    "仅类别通过率（四类各0.25）": "仅类别\n通过率",
}
cols = list(scen.keys())
mat = np.zeros((len(ORDER), len(cols)))
for ci, c in enumerate(cols):
    for mi, mid in enumerate(ORDER):
        mat[mi, ci] = scen[c]["ranks"][mid]
# color 1=dark green best -> 8=light gray/pinkish
from matplotlib.colors import LinearSegmentedColormap
cmap = LinearSegmentedColormap.from_list("rankcmap", ["#2F5D50", "#7FA89B", "#D9E4DE", "#F4E9D8", "#E8C9BE"])
im = ax2.imshow(mat, cmap=cmap, vmin=1, vmax=8, aspect="auto")
for mi in range(len(ORDER)):
    for ci in range(len(cols)):
        rk = int(round(mat[mi, ci]))
        ax2.text(ci, mi, str(rk), ha="center", va="center", fontsize=8.2,
                 color="white" if rk <= 3 else "#1F2937", fontweight="bold" if rk == 1 else "normal")
ax2.set_yticks(range(len(ORDER)))
ax2.set_yticklabels([DISP[m] for m in ORDER], fontsize=8.4)
ax2.set_xticks(range(len(cols)))
ax2.set_xticklabels([short_names.get(c, c) for c in cols], fontsize=7.5)
ax2.set_title("（b）6 种评分权重情景下的综合得分名次（1=第 1 名）", fontsize=10.2, fontweight="bold", loc="left")
ax2.set_xticks(np.arange(-0.5, len(cols), 1), minor=True)
ax2.set_yticks(np.arange(-0.5, len(ORDER), 1), minor=True)
ax2.grid(which="minor", color="white", linewidth=1.2)
ax2.tick_params(which="minor", length=0)
ax2.tick_params(which="major", length=0)
for sp in ax2.spines.values():
    sp.set_visible(False)

fig.text(0.5, 0.012,
         "注：Wilson 区间将 40 道题视为二项抽样单位，仅反映题项抽样不确定性；权重情景见报告 05，中后段模型分差 <1 分，名次随权重与单题变动敏感。",
         ha="center", fontsize=7.5, color="#4B5563")
fig.subplots_adjust(left=0.125, right=0.985, top=0.90, bottom=0.17, wspace=0.52)
fig.savefig("paper_figures/fig7_robustness.png", dpi=300, bbox_inches="tight", pad_inches=0.08, facecolor="white")
plt.close(fig)
print("saved fig7_robustness.png")

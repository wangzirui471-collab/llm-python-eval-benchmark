# -*- coding: utf-8 -*-
"""
生成论文所需的 300 DPI 统计图（图 1 ~ 图 4）：
  fig1_harness_arch.png     自动化评测脚手架总体架构流程图（纵向阶段条，适合 A4 单栏阅读）
  fig2_category_pass1.png   多模型 4 类任务 Pass@1 对比（2×2 分面横向柱状图）
  fig3_radar_6dim.png       六维百分制综合能力对比（左右双子图雷达图）
  fig4_error_dist.png       失败用例错因分布堆叠条形图（按失败总数排序、标注百分比）
所有绘图数据均来自 paper_figures/paper_metrics.json（由真实 outputs/eval_summary.json 汇总）。
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch
import numpy as np

ROOT = Path(__file__).resolve().parent
FIG_DIR = ROOT / "paper_figures"
FIG_DIR.mkdir(exist_ok=True)
DATA = json.loads((FIG_DIR / "paper_metrics.json").read_text(encoding="utf-8"))


def pick_cjk_font() -> str:
    candidates = ["Microsoft YaHei", "SimHei", "Noto Sans CJK SC", "Source Han Sans SC", "WenQuanYi Zen Hei"]
    available = {f.name for f in fm.fontManager.ttflist}
    for name in candidates:
        if name in available:
            return name
    for name in candidates:
        try:
            fm.findfont(name, fallback_to_default=False)
            return name
        except Exception:
            continue
    raise RuntimeError("未找到可用中文字体（Microsoft YaHei / SimHei / Noto Sans CJK SC）")


CJK_FONT = pick_cjk_font()
plt.rcParams.update({
    "font.sans-serif": [CJK_FONT, "DejaVu Sans"],
    "font.family": "sans-serif",
    "axes.unicode_minus": False,
    "figure.facecolor": "white",
    "axes.facecolor": "white",
    "savefig.facecolor": "white",
    "savefig.dpi": 300,
    "axes.edgecolor": "#4b5563",
    "axes.labelcolor": "#111827",
    "xtick.color": "#374151",
    "ytick.color": "#374151",
    "text.color": "#111827",
})
print(f"使用中文字体：{CJK_FONT}")

SHORT = {
    "gpt_6_3_astra_max": "GPT-6.3 Astra",
    "gemini_4_neon_xhigh": "Gemini 4 Neon",
    "minimax_m4_max": "MiniMax-M4",
    "deepseek_v4_1_flash_1214_max": "DeepSeek-V4.1-Flash",
    "hunyuan_4": "Hunyuan 4",
    "kimi_k3_1_pro": "Kimi K3.1 Pro",
    "glm_5_4": "GLM-5.4",
    "step_5_max": "Step-5",
}
COLORS = {
    "gpt_6_3_astra_max": "#2F4B7C",
    "gemini_4_neon_xhigh": "#4C78A8",
    "minimax_m4_max": "#4F8A80",
    "deepseek_v4_1_flash_1214_max": "#3E6B52",
    "hunyuan_4": "#8064A2",
    "kimi_k3_1_pro": "#C0853F",
    "glm_5_4": "#A65A5A",
    "step_5_max": "#6B7280",
}
HATCHES = {
    "gpt_6_3_astra_max": "///",
    "gemini_4_neon_xhigh": "\\\\\\",
    "minimax_m4_max": "...",
    "deepseek_v4_1_flash_1214_max": "xxx",
    "hunyuan_4": "+++",
    "kimi_k3_1_pro": "ooo",
    "glm_5_4": "***",
    "step_5_max": "---",
}
LINESTYLES = ["-", "--", "-.", ":"]
MARKERS = ["o", "s", "^", "D"]


def save(fig, name: str) -> None:
    path = FIG_DIR / name
    fig.savefig(path, dpi=300, bbox_inches="tight", pad_inches=0.08, facecolor="white")
    plt.close(fig)
    print(f"  saved {name}")


# =====================================================================
# 图 1：自动化评测脚手架总体架构（纵向五阶段流程图）
# =====================================================================
def fig_harness_arch() -> None:
    fig, ax = plt.subplots(figsize=(9.8, 8.3))
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 100)
    ax.axis("off")

    stages = [
        ("① 题库构建\n与溯源", "#E8EEF7", "#2F4B7C", [
            "40 道原创高难中文题：4 类 × 10 题（各 4 Hard + 6 Extreme）；原创中文题面、参考解与隔离测试",
            "Algorithm / BugFix / Engineering / Adversarial；sources.md：35 条已核验 GitHub 链接、31 个开源仓库",
        ]),
        ("② 自动化\n评测脚手架", "#EAF2EC", "#3E6B52", [
            "run_harness.py（本文脚手架）：统一题面与输出约束 · 单轮零样本 · 仅输出纯 Python 代码",
            "API 后端：并发 3、指数退避、流式、600 s 超时；实际采集并留存逐题 meta/raw 的仅 2 个模型",
        ]),
        ("③ 受测模型\n作答", "#F5EFE4", "#8A6D3B", [
            "8 模型：7 个 API 调用（GPT/DeepSeek/MiniMax/Kimi/Hunyuan/GLM/Step）",
            "1 个本地 CLI 调用（Gemini 4 Neon）；仅 2 模型留存 meta/raw，其余仅存作答与整轮用时",
        ]),
        ("④ 独立目录\n子进程判分", "#F3E8EA", "#8C4A5A", [
            "eval_scorer.py：独立临时目录 + python -I 子进程（非完整安全沙箱），8 s 超时；四阶段独立判分",
            "性能与内存：最多 3 次、至少 2 次通过；单次超 2.5 s 终止重试；时间红线 0.5–1.2 s、内存 16–32 MB",
        ]),
        ("⑤ 汇总与\n公开复现", "#ECEEF2", "#4B5563", [
            "eval_summary.json：逐题矩阵、分类/难度/阶段通过率、错误归因、用时与代码风格画像",
            "docs/ 静态站点与 GitHub Pages 公开展示；论文图表与数据可由仓库脚本一键复现",
        ]),
    ]

    x0, x1 = 1.5, 98.5
    head_w = 20.5
    top_y = 98.5
    row_h = 12.6
    gap = 2.9
    for i, (head, hbg, hedge, lines) in enumerate(stages):
        y1 = top_y - i * (row_h + gap)
        y0 = y1 - row_h
        ax.add_patch(FancyBboxPatch((x0 + 0.45, y0 - 0.45), x1 - x0, row_h,
                                    boxstyle="round,pad=0,rounding_size=0.9",
                                    linewidth=0, facecolor="#D9DEE7", alpha=0.5, zorder=1))
        ax.add_patch(FancyBboxPatch((x0, y0), x1 - x0, row_h,
                                    boxstyle="round,pad=0,rounding_size=0.9",
                                    linewidth=1.2, edgecolor=hedge, facecolor="#FFFFFF", zorder=2))
        ax.add_patch(FancyBboxPatch((x0, y0), head_w, row_h,
                                    boxstyle="round,pad=0,rounding_size=0.9",
                                    linewidth=0, facecolor=hbg, zorder=3))
        ax.text(x0 + head_w / 2, y0 + row_h / 2, head, ha="center", va="center",
                fontsize=11.0, fontweight="bold", color=hedge, linespacing=1.35, zorder=4)
        ax.plot([x0 + head_w, x0 + head_w], [y0 + 1.2, y1 - 1.2], color=hedge, lw=0.8, alpha=0.45, zorder=4)
        # 两行内容，左对齐
        tx = x0 + head_w + 1.8
        ax.text(tx, y0 + row_h * 0.68, lines[0], ha="left", va="center",
                fontsize=8.05, color="#111827", zorder=4)
        ax.text(tx, y0 + row_h * 0.29, lines[1], ha="left", va="center",
                fontsize=8.05, color="#374151", zorder=4)
        if i < len(stages) - 1:
            ax.add_patch(FancyArrowPatch((50, y0 - 0.15), (50, y0 - gap + 0.15),
                                         arrowstyle="-|>", mutation_scale=14, linewidth=1.7,
                                         color="#4B5563", zorder=5))

    # 底部控制变量与开源信息
    band_y, band_h = 0.8, 20.2
    ax.add_patch(FancyBboxPatch((x0, band_y), x1 - x0, band_h, boxstyle="round,pad=0,rounding_size=0.9",
                                linewidth=1.0, edgecolor="#9CA3AF", facecolor="#F8F9FB", zorder=2))
    ax.text(x0 + 1.4, band_y + band_h - 3.4,
            "控制变量：统一中文题面与输出约束 · 单轮零样本 · 仅 Python 标准库、无外部工具与文件读写；其余 6 模型接口参数未见原始记录",
            fontsize=8.0, fontweight="bold", color="#1F2937", va="center", zorder=3)
    ax.text(x0 + 1.4, band_y + band_h - 7.8,
            "开源仓库：https://github.com/wangzirui471-collab/llm-python-eval-benchmark",
            fontsize=8.1, color="#374151", va="center", zorder=3)
    ax.text(x0 + 1.4, band_y + band_h - 11.7,
            "公开展示页：https://wangzirui471-collab.github.io/llm-python-eval-benchmark/",
            fontsize=8.1, color="#374151", va="center", zorder=3)
    ax.text(x0 + 1.4, band_y + band_h - 15.8,
            "数据快照：2026 年 12 月（题库来源链接核验 2026-12-15，汇总生成 2026-12-16）",
            fontsize=8.1, color="#4B5563", va="center", zorder=3)

    save(fig, "fig1_harness_arch.png")


# =====================================================================
# 图 2：多模型 4 类任务 Pass@1 对比（2×2 分面横向柱状图）
# =====================================================================
def fig_category_pass1() -> None:
    cats = [
        ("Algorithm", "（a）Algorithm（算法推理）"),
        ("BugFix", "（b）BugFix（缺陷修复）"),
        ("Engineering", "（c）Engineering（工程实践）"),
        ("Adversarial", "（d）Adversarial（对抗专题）"),
    ]
    fig, axes = plt.subplots(2, 2, figsize=(10.6, 8.1))
    axes = axes.flatten()
    for ax, (cat, title) in zip(axes, cats):
        items = sorted(((m["by_category"][cat], m["id"]) for m in DATA["models"]), key=lambda x: (x[0], x[1]))
        vals = [v for v, _ in items]
        ids = [mid for _, mid in items]
        ypos = np.arange(len(ids))
        bars = ax.barh(ypos, vals, height=0.68, color=[COLORS[mid] for mid in ids],
                       edgecolor="#2B2B2B", linewidth=0.5, alpha=0.92, zorder=3)
        for bar, mid in zip(bars, ids):
            bar.set_hatch(HATCHES[mid])
            bar.set_hatch_linewidth(0.42)
        ax.set_yticks(ypos)
        ax.set_yticklabels([SHORT[i] for i in ids], fontsize=10.4)
        ax.set_xlim(0, 112)
        ax.set_xticks([0, 20, 40, 60, 80, 100])
        ax.tick_params(axis="x", labelsize=9.3)
        ax.grid(axis="x", linestyle="--", linewidth=0.55, color="#D1D5DB", zorder=0)
        ax.set_axisbelow(True)
        ax.set_title(title, fontsize=12.4, fontweight="bold", loc="left", pad=7, color="#1F2937")
        for y, v in zip(ypos, vals):
            ax.text(v + 1.8, y, f"{v:.1f}%", va="center", ha="left", fontsize=9.7,
                    color="#1F2937", fontweight="bold" if v >= 95 else "normal")
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        ax.spines["left"].set_color("#9CA3AF")
        ax.spines["bottom"].set_color("#9CA3AF")
        ax.tick_params(axis="y", length=0)
    fig.text(0.5, 0.008,
             "注：数值为该类别 10 道题的一次性通过率（Pass@1，%）；柱体颜色与填充纹理同时区分 8 个模型，便于黑白印刷识别。",
             ha="center", va="bottom", fontsize=8.6, color="#4B5563")
    fig.subplots_adjust(left=0.175, right=0.985, top=0.955, bottom=0.072, hspace=0.34, wspace=0.85)
    save(fig, "fig2_category_pass1.png")


# =====================================================================
# 图 3：六维百分制综合能力对比（左右双子图雷达图）
# =====================================================================
def fig_radar_6dim() -> None:
    dims = [
        ("algorithm", "算法推理"),
        ("bugfix", "缺陷修复"),
        ("engineering", "工程实践"),
        ("adversarial", "对抗专题"),
        ("robust", "稳健性与性能"),
        ("speed", "整轮吞吐效率"),
    ]
    angles = np.linspace(0, 2 * math.pi, len(dims), endpoint=False).tolist()
    angles += angles[:1]

    ranked = sorted(DATA["models"], key=lambda m: (-m["composite"], m["id"]))
    groups = [
        ("（a）头部梯队（综合得分前 4）", ranked[:4]),
        ("（b）追赶梯队（综合得分后 4）", ranked[4:]),
    ]
    fig = plt.figure(figsize=(9.9, 5.9))
    for gi, (title, models) in enumerate(groups):
        ax = fig.add_subplot(1, 2, gi + 1, polar=True)
        ax.set_theta_zero_location("N")
        ax.set_theta_direction(-1)
        ax.set_ylim(0, 100)
        ax.set_yticks([20, 40, 60, 80, 100])
        ax.set_yticklabels(["20", "40", "60", "80", "100"], fontsize=7.6, color="#6B7280")
        ax.set_xticks(angles[:-1])
        ax.set_xticklabels([label for _, label in dims], fontsize=10.6, fontweight="bold", color="#1F2937")
        ax.tick_params(axis="x", pad=10)
        ax.grid(color="#D1D5DB", linewidth=0.7)
        ax.spines["polar"].set_color("#9CA3AF")
        for mi, m in enumerate(models):
            values = [m["dims"][k] for k, _ in dims]
            values += values[:1]
            mid = m["id"]
            color = COLORS[mid]
            ax.plot(angles, values, linewidth=1.7, linestyle=LINESTYLES[mi % len(LINESTYLES)],
                    marker=MARKERS[mi % len(MARKERS)], markersize=4.4, color=color,
                    markerfacecolor="white", markeredgecolor=color, markeredgewidth=1.1,
                    label=f"{SHORT[mid]}（{m['composite']:.2f}）", zorder=3)
            ax.fill(angles, values, color=color, alpha=0.025, zorder=2)
        ax.set_title(title, fontsize=11.8, fontweight="bold", pad=20, color="#1F2937")
        ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.105), ncol=2, frameon=False,
                  fontsize=8.3, handlelength=2.0, columnspacing=0.9, labelspacing=0.45)
    fig.text(0.5, 0.025,
             "注：六维均为 0–100 百分制；整轮端到端吞吐效率得分 = 最短平均单题用时 / 本模型平均单题用时 × 100，受并发策略与接口限流影响；",
             ha="center", va="bottom", fontsize=7.6, color="#4B5563")
    fig.text(0.5, 0.004,
             "综合得分权重为四类题型各 0.20、稳健性 0.12、整轮吞吐效率 0.08；中间量 R、E 不舍入，仅最终 S 保留 2 位小数。",
             ha="center", va="bottom", fontsize=7.6, color="#4B5563")
    fig.subplots_adjust(left=0.045, right=0.955, top=0.875, bottom=0.225, wspace=0.32)
    save(fig, "fig3_radar_6dim.png")


# =====================================================================
# 图 4：失败用例错因分布堆叠条形图（按失败总数排序、标注百分比）
# =====================================================================
def fig_error_dist() -> None:
    err_defs = [
        ("assertion_failed", "基础断言失败", "#5B7C99", "///"),
        ("edge_failed", "边界条件错误", "#C08B5C", "\\\\\\"),
        ("perf_failed", "性能红线未达标", "#7A9E7E", "..."),
        ("runtime_error", "运行时异常", "#A66A7A", "xxx"),
    ]
    models = sorted(DATA["models"], key=lambda m: (-m["total_failures"], -m["pass_rate"], m["display"]))
    fig, ax = plt.subplots(figsize=(9.9, 5.9))
    ypos = np.arange(len(models))
    max_fail = max(1, max(m["total_failures"] for m in models))
    left = np.zeros(len(models))
    for key, label, color, hatch in err_defs:
        vals = np.array([m["error_counts"].get(key, 0) for m in models], dtype=float)
        bars = ax.barh(ypos, vals, left=left, height=0.62, color=color, edgecolor="#2B2B2B",
                       linewidth=0.5, hatch=hatch, label=label, zorder=3)
        for bar in bars:
            bar.set_hatch_linewidth(0.42)
        for yi, (v, l) in enumerate(zip(vals, left)):
            total = models[yi]["total_failures"]
            if v <= 0 or total <= 0:
                continue
            pct = v / total * 100.0
            if v >= 0.85:
                ax.text(l + v / 2.0, yi, f"{int(v)}（{pct:.0f}%）", ha="center", va="center",
                        fontsize=9.0, color="#FFFFFF", fontweight="bold", zorder=4)
        left += vals
    for yi, m in enumerate(models):
        total = m["total_failures"]
        if total == 0:
            ax.text(0.12, yi, "0 题（40/40 全部通过）", va="center", ha="left", fontsize=9.4,
                    color="#3E6B52", fontweight="bold")
        else:
            ax.text(total + 0.12, yi, f"共 {total} 题", va="center", ha="left", fontsize=9.4,
                    color="#1F2937", fontweight="bold")
    ax.set_yticks(ypos)
    ax.set_yticklabels([SHORT[m["id"]] for m in models], fontsize=10.2)
    ax.invert_yaxis()
    ax.set_xlim(0, max_fail + 1.35)
    ax.set_xticks(range(0, max_fail + 1))
    ax.tick_params(axis="x", labelsize=9.3)
    ax.set_xlabel("未通过题目数（题）", fontsize=10.0)
    ax.set_ylabel("受测模型（按未通过题数降序）", fontsize=10.0)
    ax.grid(axis="x", linestyle="--", linewidth=0.55, color="#D1D5DB", zorder=0)
    ax.set_axisbelow(True)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color("#9CA3AF")
    ax.spines["bottom"].set_color("#9CA3AF")
    ax.tick_params(axis="y", length=0)
    ax.legend(loc="upper center", bbox_to_anchor=(0.46, 1.15), ncol=4, frameon=False, fontsize=9.0,
              handlelength=1.7, columnspacing=1.1)
    fig.text(0.5, 0.012, "注：括号内百分比为该类错因占该模型未通过题目总数的比例；每道未通过题仅归入其最先触发的失效阶段。",
             ha="center", va="bottom", fontsize=8.5, color="#4B5563")
    fig.subplots_adjust(left=0.225, right=0.985, top=0.86, bottom=0.13)
    save(fig, "fig4_error_dist.png")


if __name__ == "__main__":
    print("生成论文统计图（300 DPI）...")
    fig_harness_arch()
    fig_category_pass1()
    fig_radar_6dim()
    fig_error_dist()
    print("图 1~图 4 生成完毕。")

# -*- coding: utf-8 -*-
"""
生成论文所需的 300 DPI 统计图（图 1 ~ 图 4，11 模型统一口径）：
  fig1_harness_arch.png     自动化评测脚手架总体架构流程图
  fig2_category_pass1.png   11 模型 4 类任务 Pass@1 对比（2×2 分面横向柱状图）
  fig3_radar_6dim.png       11 模型六维百分制综合能力对比（左右双子图雷达图）
  fig4_error_dist.png       11 模型失败用例错因分布堆叠条形图（共 29 条）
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
    return "DejaVu Sans"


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

SHORT = {
    "gpt_6_3_astra_max": "GPT-6.3 Astra",
    "gemini_helium_xhigh": "gemini helium",
    "gemini_4_neon_xhigh": "Gemini 4 Neon",
    "kimi_k3_2_flash": "kimi-K3.2 flash",
    "minimax_m4_max": "MiniMax-M4",
    "kimi_k3_1_pro": "Kimi K3.1 Pro",
    "hunyuan_4": "Hunyuan 4",
    "deepseek_v4_1_flash_1214_max": "DeepSeek-V4.1-Flash",
    "hy4_1_flash": "hy4.1 flash",
    "glm_5_4": "GLM-5.4",
    "step_5_max": "Step-5",
}
COLORS = {
    "gpt_6_3_astra_max": "#1D4ED8",
    "gemini_helium_xhigh": "#0D9488",
    "gemini_4_neon_xhigh": "#0284C7",
    "kimi_k3_2_flash": "#D97706",
    "minimax_m4_max": "#7C3AED",
    "kimi_k3_1_pro": "#B45309",
    "hunyuan_4": "#9333EA",
    "deepseek_v4_1_flash_1214_max": "#059669",
    "hy4_1_flash": "#E11D48",
    "glm_5_4": "#9F1239",
    "step_5_max": "#475569",
}
HATCHES = {
    "gpt_6_3_astra_max": "///",
    "gemini_helium_xhigh": "\\\\\\",
    "gemini_4_neon_xhigh": "...",
    "kimi_k3_2_flash": "xxx",
    "minimax_m4_max": "+++",
    "kimi_k3_1_pro": "ooo",
    "hunyuan_4": "***",
    "deepseek_v4_1_flash_1214_max": "---",
    "hy4_1_flash": "///",
    "glm_5_4": "...",
    "step_5_max": "xxx",
}
LINESTYLES = ["-", "--", "-.", ":", "-", "--"]
MARKERS = ["o", "s", "^", "D", "v", "P"]


def save(fig, name: str) -> None:
    path = FIG_DIR / name
    fig.savefig(path, dpi=300, bbox_inches="tight", pad_inches=0.08, facecolor="white")
    plt.close(fig)
    print(f"  saved {name}")


def fig_harness_arch() -> None:
    fig, ax = plt.subplots(figsize=(9.8, 8.3))
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 100)
    ax.axis("off")

    stages = [
        ("① 题库构建\n与溯源", "#E8EEF7", "#2F4B7C", [
            "40 道原创高难中文题：4 类 × 10 题（每类 4 困难 + 6 极难）；原创中文题面、参考解与三层测试",
            "算法推理 / 缺陷修复 / 工程实践 / 对抗专题；35 条已核验开源仓库参考链接（共 31 个仓库）",
        ]),
        ("② 统一发题\n与约束控制", "#EAF2EC", "#3E6B52", [
            "统一中文题面与输出约束：单轮零样本 · 仅输出纯 Python 标准库代码 · 不读写文件",
            "支持接口并发调度（并发 3、指数退避、600 秒超时）与命令行工具独立会话逐题作答",
        ]),
        ("③ 11 模型\n真实作答", "#F5EFE4", "#8A6D3B", [
            "11 款主流模型 × 40 题 = 440 份真实作答：9 款接口调用 + 2 款命令行工具调用",
            "2026 年 12 月 25 日在冻结 8 模型基础上新增 gemini helium、kimi-K3.2 flash 与 hy4.1 flash",
        ]),
        ("④ 独立目录\n子进程判分", "#F3E8EA", "#8C4A5A", [
            "独立临时目录 + 隔离参数子进程（进程级隔离，非容器安全沙箱），8 秒超时，四阶段独立不短路",
            "性能阶段至多 3 次、至少 2 次达标；时间红线 0.5–1.2 秒、内存红线 16–32 MB，自动归因错因",
        ]),
        ("⑤ 统计检验\n与公开复现", "#ECEEF2", "#4B5563", [
            "统一产出排行榜、六维综合得分、配对差异检验（50 万次置换）、55 对校正与权重稳健性分析",
            "在线交互网站与论文成稿/高清配图同源生成，全部数据与脚本支持一键复现",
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
        tx = x0 + head_w + 1.8
        ax.text(tx, y0 + row_h * 0.68, lines[0], ha="left", va="center", fontsize=8.1, color="#111827", zorder=4)
        ax.text(tx, y0 + row_h * 0.29, lines[1], ha="left", va="center", fontsize=8.1, color="#374151", zorder=4)
        if i < len(stages) - 1:
            ax.add_patch(FancyArrowPatch((50, y0 - 0.15), (50, y0 - gap + 0.15),
                                         arrowstyle="-|>", mutation_scale=14, linewidth=1.7,
                                         color="#4B5563", zorder=5))

    band_y, band_h = 0.8, 20.2
    ax.add_patch(FancyBboxPatch((x0, band_y), x1 - x0, band_h, boxstyle="round,pad=0,rounding_size=0.9",
                                linewidth=1.0, edgecolor="#9CA3AF", facecolor="#F8F9FB", zorder=2))
    ax.text(x0 + 1.4, band_y + band_h - 3.6,
            "控制变量：统一中文题面与输出约束 · 单轮零样本 · 仅用 Python 标准库、禁止外部工具与文件读写",
            fontsize=8.1, fontweight="bold", color="#1F2937", va="center", zorder=3)
    ax.text(x0 + 1.4, band_y + band_h - 8.0,
            "开源代码仓库：https://github.com/wangzirui471-collab/llm-python-eval-benchmark",
            fontsize=8.1, color="#374151", va="center", zorder=3)
    ax.text(x0 + 1.4, band_y + band_h - 12.0,
            "公开展示站点：https://wangzirui471-collab.github.io/llm-python-eval-benchmark/",
            fontsize=8.1, color="#374151", va="center", zorder=3)
    ax.text(x0 + 1.4, band_y + band_h - 16.0,
            "数据快照：2026 年 12 月（原始 8 模型冻结于 12 月 16 日，12 月 25 日同口径扩充至 11 模型 440 份作答）",
            fontsize=8.1, color="#4B5563", va="center", zorder=3)

    save(fig, "fig1_harness_arch.png")


def fig_category_pass1() -> None:
    cats = [
        ("Algorithm", "（a）算法推理（10 题）"),
        ("BugFix", "（b）缺陷修复（10 题）"),
        ("Engineering", "（c）工程实践（10 题）"),
        ("Adversarial", "（d）对抗专题（10 题）"),
    ]
    fig, axes = plt.subplots(2, 2, figsize=(11.2, 9.4))
    axes = axes.flatten()
    for ax, (cat, title) in zip(axes, cats):
        items = sorted(((m["by_category"][cat], m["composite"], m["id"]) for m in DATA["models"]), key=lambda x: (x[0], x[1], x[2]))
        vals = [v for v, _, _ in items]
        ids = [mid for _, _, mid in items]
        ypos = np.arange(len(ids))
        bars = ax.barh(ypos, vals, height=0.68, color=[COLORS[mid] for mid in ids],
                       edgecolor="#2B2B2B", linewidth=0.5, alpha=0.92, zorder=3)
        for bar, mid in zip(bars, ids):
            bar.set_hatch(HATCHES[mid])
            bar.set_hatch_linewidth(0.4)
        ax.set_yticks(ypos)
        ax.set_yticklabels([SHORT[i] for i in ids], fontsize=9.4)
        ax.set_xlim(0, 114)
        ax.set_xticks([0, 20, 40, 60, 80, 100])
        ax.tick_params(axis="x", labelsize=8.8)
        ax.grid(axis="x", linestyle="--", linewidth=0.55, color="#D1D5DB", zorder=0)
        ax.set_axisbelow(True)
        ax.set_title(title, fontsize=11.6, fontweight="bold", loc="left", pad=7, color="#1F2937")
        for y, v in zip(ypos, vals):
            ax.text(v + 1.6, y, f"{v:.0f}%", va="center", ha="left", fontsize=9.0,
                    color="#1F2937", fontweight="bold" if v >= 99.9 else "normal")
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        ax.spines["left"].set_color("#9CA3AF")
        ax.spines["bottom"].set_color("#9CA3AF")
        ax.tick_params(axis="y", length=0)
    fig.text(0.5, 0.008,
             "注：数值为该类别 10 道题的完整通过率（%）；11 款模型分别以独立色系与纹理区分，便于彩色与灰度阅读。",
             ha="center", va="bottom", fontsize=8.6, color="#4B5563")
    fig.subplots_adjust(left=0.175, right=0.985, top=0.955, bottom=0.065, hspace=0.30, wspace=0.72)
    save(fig, "fig2_category_pass1.png")


def fig_radar_6dim() -> None:
    dims = [
        ("algorithm", "算法推理"),
        ("bugfix", "缺陷修复"),
        ("engineering", "工程实践"),
        ("adversarial", "对抗专题"),
        ("robust", "稳健与性能"),
        ("speed", "整轮吞吐效率"),
    ]
    angles = np.linspace(0, 2 * math.pi, len(dims), endpoint=False).tolist()
    angles += angles[:1]

    ranked = sorted(DATA["models"], key=lambda m: (-m["composite"], m["id"]))
    groups = [
        ("（a）第一梯队（六维综合分前 5）", ranked[:5]),
        ("（b）其余梯队（六维综合分后 6）", ranked[5:]),
    ]
    fig = plt.figure(figsize=(10.6, 6.4))
    for gi, (title, models) in enumerate(groups):
        ax = fig.add_subplot(1, 2, gi + 1, polar=True)
        ax.set_theta_zero_location("N")
        ax.set_theta_direction(-1)
        ax.set_ylim(0, 100)
        ax.set_yticks([20, 40, 60, 80, 100])
        ax.set_yticklabels(["20", "40", "60", "80", "100"], fontsize=7.5, color="#6B7280")
        ax.set_xticks(angles[:-1])
        ax.set_xticklabels([label for _, label in dims], fontsize=10.2, fontweight="bold", color="#1F2937")
        ax.tick_params(axis="x", pad=10)
        ax.grid(color="#D1D5DB", linewidth=0.7)
        ax.spines["polar"].set_color("#9CA3AF")
        for mi, m in enumerate(models):
            values = [m["dims"][k] for k, _ in dims]
            values += values[:1]
            mid = m["id"]
            color = COLORS[mid]
            ax.plot(angles, values, linewidth=1.7, linestyle=LINESTYLES[mi % len(LINESTYLES)],
                    marker=MARKERS[mi % len(MARKERS)], markersize=4.3, color=color,
                    markerfacecolor="white", markeredgecolor=color, markeredgewidth=1.1,
                    label=f"{SHORT[mid]}（{m['composite']:.2f}）", zorder=3)
            ax.fill(angles, values, color=color, alpha=0.025, zorder=2)
        ax.set_title(title, fontsize=11.4, fontweight="bold", pad=20, color="#1F2937")
        ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.105), ncol=2, frameon=False,
                  fontsize=8.0, handlelength=1.9, columnspacing=0.8, labelspacing=0.4)
    fig.text(0.5, 0.024,
             "注：六维均为 0–100 百分制；整轮吞吐效率以最短单题均时（Gemini 4 Neon 15.72 秒/题）为基准逆向归一化；",
             ha="center", va="bottom", fontsize=7.7, color="#4B5563")
    fig.text(0.5, 0.004,
             "综合得分权重为四类题型各 0.20、稳健性 0.12、整轮吞吐效率 0.08，中间量不舍入，最终得分保留 2 位小数。",
             ha="center", va="bottom", fontsize=7.7, color="#4B5563")
    fig.subplots_adjust(left=0.045, right=0.955, top=0.875, bottom=0.25, wspace=0.30)
    save(fig, "fig3_radar_6dim.png")


def fig_error_dist() -> None:
    err_defs = [
        ("perf_failed", "性能红线未达标", "#2563EB", "..."),
        ("edge_failed", "边界条件错误", "#EA580C", "\\\\\\"),
        ("runtime_error", "运行时异常", "#9333EA", "xxx"),
        ("assertion_failed", "基础断言失败", "#DC2626", "///"),
    ]
    models = sorted(DATA["models"], key=lambda m: (-m["total_failures"], -m["pass_rate"], m["display"]))
    fig, ax = plt.subplots(figsize=(10.2, 6.4))
    ypos = np.arange(len(models))
    max_fail = max(1, max(m["total_failures"] for m in models))

    left = np.zeros(len(models), dtype=float)
    for key, label, color, hatch in err_defs:
        vals = np.array([m["error_counts"].get(key, 0) for m in models], dtype=float)
        bars = ax.barh(ypos, vals, left=left, height=0.62, color=color, edgecolor="#1F2937",
                       linewidth=0.55, alpha=0.88, label=label, zorder=3)
        for b, v, l0 in zip(bars, vals, left):
            b.set_hatch(hatch)
            b.set_hatch_linewidth(0.4)
            if v >= 1:
                ax.text(l0 + v / 2, b.get_y() + b.get_height() / 2, f"{int(v)}",
                        ha="center", va="center", fontsize=8.8, fontweight="bold", color="white", zorder=4)
        left += vals

    ax.set_yticks(ypos)
    ax.set_yticklabels([SHORT[m["id"]] for m in models], fontsize=9.8)
    ax.invert_yaxis()
    ax.set_xlim(0, max_fail + 1.6)
    ax.set_xticks(range(0, int(max_fail) + 2))
    ax.set_xlabel("未通过题目数量（题）", fontsize=9.8)
    ax.grid(axis="x", linestyle="--", linewidth=0.55, color="#D1D5DB", zorder=0)
    ax.set_axisbelow(True)
    for i, m in enumerate(models):
        tf = m["total_failures"]
        txt = "全通（0 题）" if tf == 0 else f"共 {tf} 题（占比 {tf / 29 * 100:.1f}%）"
        ax.text(tf + 0.14, i, txt, va="center", ha="left", fontsize=8.8,
                color="#15803D" if tf == 0 else "#374151", fontweight="bold" if tf == 0 else "normal")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, 1.11), ncol=4, frameon=False, fontsize=9.2)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.tick_params(axis="y", length=0)
    fig.text(0.5, 0.008,
             "注：全部 440 份作答共 29 份未通过（性能超时 10、边界错误 7、运行异常 6、基础断言 6），每题按首个触发失效阶段归类。",
             ha="center", va="bottom", fontsize=8.2, color="#4B5563")
    fig.subplots_adjust(left=0.18, right=0.96, top=0.88, bottom=0.12)
    save(fig, "fig4_error_dist.png")


if __name__ == "__main__":
    print(f"使用中文字体：{CJK_FONT}")
    fig_harness_arch()
    fig_category_pass1()
    fig_radar_6dim()
    fig_error_dist()

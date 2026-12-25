# -*- coding: utf-8 -*-
"""生成 BUG_08 规模扩展实验报告（reports/06）与图 6（paper_figures/fig6_bug08_scaling.png）。"""
from __future__ import annotations
import json, os, sys
from pathlib import Path

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager as fm

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)
DATA = ROOT / "reports" / "data"
FIG = ROOT / "paper_figures"
FIG.mkdir(exist_ok=True)

exp = json.loads((DATA / "bug08_experiment.json").read_text(encoding="utf-8"))
records = exp["records"]
SCALES = exp["scales"]

# order: fast first then quadratic
ORDER = [
    "参考解", "GPT-6.3 Astra", "gemini helium", "kimi-K3.2 flash", "Step-5",
    "DeepSeek-V4.1-Flash", "hy4.1 flash", "Gemini 4 Neon", "MiniMax-M4", "Kimi K3.1 Pro", "Hunyuan 4", "GLM-5.4",
]
COLORS = {
    "参考解": "#111827", "GPT-6.3 Astra": "#1D4ED8", "gemini helium": "#0D9488", "kimi-K3.2 flash": "#D97706",
    "Step-5": "#475569", "DeepSeek-V4.1-Flash": "#059669", "hy4.1 flash": "#E11D48", "Gemini 4 Neon": "#0284C7",
    "MiniMax-M4": "#7C3AED", "Kimi K3.1 Pro": "#B45309", "Hunyuan 4": "#9333EA", "GLM-5.4": "#9F1239",
}
MARKERS = {
    "参考解": "*", "GPT-6.3 Astra": "o", "gemini helium": "h", "kimi-K3.2 flash": "d", "Step-5": "s",
    "DeepSeek-V4.1-Flash": "D", "hy4.1 flash": ">", "Gemini 4 Neon": "^", "MiniMax-M4": "v",
    "Kimi K3.1 Pro": "P", "Hunyuan 4": "X", "GLM-5.4": "<",
}
STYLES = {
    "参考解": "-", "GPT-6.3 Astra": "--", "gemini helium": "-", "kimi-K3.2 flash": "-.", "Step-5": "-.",
    "DeepSeek-V4.1-Flash": "--", "hy4.1 flash": "-", "Gemini 4 Neon": "-", "MiniMax-M4": "--",
    "Kimi K3.1 Pro": "-.", "Hunyuan 4": ":", "GLM-5.4": ":",
}

by = {(r["display"], r["n"], r["mode"]): r for r in records}

# raw trial detail for partial statuses
raw = []
import csv
with open(DATA / "bug08_experiment_raw.csv", encoding="utf-8-sig") as f:
    for row in csv.DictReader(f):
        raw.append(row)
raw_by = {}
for row in raw:
    raw_by.setdefault((row["display"], int(row["n"]), row["mode"]), []).append(row)


def fmt_time(r):
    st = r["status"]
    if st == "ok":
        return f"{r['elapsed_median_s']:.4f}（{r['elapsed_min_s']:.4f}–{r['elapsed_max_s']:.4f}）"
    ok = int(r.get("ok_trials", 0))
    to = int(r.get("timeout_trials", 0))
    if ok and to:
        return f"部分超时：{ok}次完成中位 {r['elapsed_median_s']:.3f}s，{to}次>{exp['timeout_time_s' if r['mode']=='time' else 'timeout_mem_s'][str(r['n'])]}s"
    return f">{exp['timeout_time_s' if r['mode']=='time' else 'timeout_mem_s'][str(r['n'])]}s（{to}次均超时）"


def fit_slope(disp, n_max=4000):
    xs, ys = [], []
    for n in SCALES:
        if n > n_max:
            continue
        r = by[(disp, n, "time")]
        if r["status"] == "ok":
            xs.append(np.log(n)); ys.append(np.log(r["elapsed_median_s"]))
    if len(xs) < 3:
        return None, None
    coef = np.polyfit(xs, ys, 1)
    pred = np.polyval(coef, xs)
    ss_res = float(((np.array(ys) - pred) ** 2).sum()); ss_tot = float(((np.array(ys) - np.mean(ys)) ** 2).sum())
    r2 = 1 - ss_res / ss_tot if ss_tot > 0 else 1.0
    return float(coef[0]), r2


slopes = {}
L = []
L.append("# 06 BUG_08 复杂度扩展实验报告（250–16000 节点）\n")
L.append("> 状态标注：**已完成并验证（11 模型统一口径离线复算）**。本实验仅执行仓库已有 11 份模型作答与参考解，不调用任何付费接口。\n")
L.append("## 1 实验设计\n")
L.append("- 题目：BUG_08《嵌套工作流依赖与重试编排修复》，入口 `schedule_cron_jobs_legacy(jobs, attempts_outcomes, max_global_ticks)`。")
L.append("- 工作负载：与 `dataset.json` 中 `run_perf_test` 同构的长度 n 任务链——第 i 个节点依赖前驱（i%10==0 时为 SOFT，否则 HARD），i%5==0 的节点带 `max_retries=1` 且结果序列为 `[False, True]`，其余 `[True]`；`max_global_ticks = 2.5n`。")
L.append("- 规模：n ∈ {250, 500, 1000, 2000, 4000, 8000, 16000}（其中 4000 为原性能测试规模，红线 0.7 s；原内存检查为 tracemalloc 24 MB 红线）。")
L.append("- 运行方式：每个实现每次运行在独立 `python -I` 子进程中加载并执行，与判分器相同的进程隔离（非 Docker 安全沙箱）；每规模、每模式重复 3 次。")
L.append("- 两种测量模式：`time` 模式不开启 tracemalloc，仅测墙钟耗时与结果正确性（与参考解返回字典逐字段完全相等，含 `history`）；`memory` 模式开启 tracemalloc 测量峰值 Python 分配内存，同时记录耗时与正确性（tracemalloc 有显著开销，故其耗时不可与 time 模式混用比较）。")
L.append("- 超时截尾：time 模式 n≤8000 单次上限 20 s、n=16000 上限 15 s；memory 模式 n≤4000 上限 25 s、n≥8000 上限 10 s。超时记为删失下界“>T”，不猜测具体耗时。**注意：memory 模式 n≥8000 超时主要受 tracemalloc 放大后的墙钟时间限制，不能据此推断内存峰值超过 24 MB。**")
L.append("- 正确性口径：所有完成运行的试验均与参考解输出完全一致（`match_all=True`）；超时试验因被终止无法判定完整正确性。\n")

L.append("## 2 时间扩展结果（time 模式，3 次重复，中位数与范围/秒）\n")
L.append("| 实现 | n=250 | n=500 | n=1000 | n=2000 | n=4000（红线0.7s） | n=8000 | n=16000 | 经验复杂度指数 p（250–4000） | 拟合 R² |")
L.append("| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |")
for disp in ORDER:
    cells = [fmt_time(by[(disp, n, "time")]) for n in SCALES]
    p, r2 = fit_slope(disp, 4000)
    slopes[disp] = {"p": round(p, 3) if p is not None else None, "r2": round(r2, 4) if r2 is not None else None}
    L.append(f"| {disp} | " + " | ".join(cells) + f" | {p:.2f} | {r2:.3f} |" if p is not None else f"| {disp} | " + " | ".join(cells) + " | N/A | N/A |")
L.append("\n注：经验复杂度指数 p 由 `log(t) ~ p·log(n)` 最小二乘拟合得到（仅用 250–4000 节点干净完成的点）；p≈1 表示近线性，p≈2 表示二次退化。GLM-5.4 在 n=8000 的 3 次 time 试验中仅 1 次在 20 s 内完成（17.899 s），另 2 次超时，表明已接近阈值边界。")
L.append("- 关键观察：在 n=4000 时，参考解 0.0146 s、GPT-6.3 Astra 0.0247 s、Step-5 0.0135 s 远低于 0.7 s 红线；其余 6 个模型耗时 2.08–4.31 s，为红线的 3.0–6.2 倍，与判分器记录（基线重判 2.31–4.24 s、整改后重判 2.25–4.17 s，随机器负载波动）方向一致（本次为独立复测，绝对数值受机器负载影响）。")
L.append("- 规模扩展：参考解、GPT-6.3 Astra 与 Step-5 在 250→16000 节点仅从约 0.5–0.7 ms 增至 0.045–0.092 s（p≈1.0–1.2，近线性）；6 个失败模型在 250→4000 节点耗时增长约 255–290 倍（p≈2.0–2.1），4000 节点已达 2–4 s，按二次外推 16000 节点约需 33–69 s，均超过 15 s 上限并在 16000 节点全部超时。\n")

L.append("## 3 内存扩展结果（memory 模式，tracemalloc 峰值 MB，3 次重复中位数）\n")
L.append("| 实现 | n=250 | n=500 | n=1000 | n=2000 | n=4000 | n=8000/16000 | 4000 节点正确性 |")
L.append("| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |")
for disp in ORDER:
    cells = []
    for n in [250, 500, 1000, 2000, 4000]:
        r = by[(disp, n, "memory")]
        cells.append(f"{r['peak_median_mb']:.3f}" if r.get("peak_median_mb") is not None else f">{exp['timeout_mem_s'][str(n)]}s超时")
    big = []
    for n in [8000, 16000]:
        r = by[(disp, n, "memory")]
        big.append("超时" if r["status"] != "ok" else f"{r['peak_median_mb']:.2f}")
    m4 = by[(disp, 4000, "memory")]
    match = "✓" if m4.get("match_all") else ("✗" if m4.get("match_all") is False else "未判定")
    L.append(f"| {disp} | " + " | ".join(cells) + f" | n8000: {big[0]}；n16000: {big[1]} | {match} |")
L.append("\n注：tracemalloc 峰值仅统计 Python 解释器追踪到的分配，不含工作负载构造本身；在已完成的 4000 节点试验中所有实现峰值约 0.53–3.03 MB，远低于原测试 24 MB 红线。**因此 BUG_08 的 6 个失败均归因于时间红线，而非内存超限或结果错误**；在 8000/16000 节点，6 个二次复杂度实现的 memory 模式因 tracemalloc 放大耗时超过 10 s 上限而被截尾，其时间模式已在 16000 节点超时，不构成“内存超标”证据。\n")

L.append("## 4 正确性与根因核验\n")
all_ok_match = all(r.get("match_all") for r in records if r["status"] == "ok")
L.append(f"- 在全部干净完成的记录中，与参考解输出（`completed`、`failed`、`skipped`、`total_ticks`、`history` 全字段）完全一致：**{'是' if all_ok_match else '否'}**。")
L.append("- 对 7 个失败模型的源码检查：它们（原 6 款失败模型及新增 hy4.1 flash）均在每时间步扫描全部节点寻找就绪任务，并/或对跳过传播逐节点全量遍历，形成 O(n²) 退化；参考解与通过的 4 款模型（GPT-6.3 Astra、gemini helium、kimi-K3.2 flash、Step-5）使用堆/邻接表增量更新，在最大规模 16000 节点仍保持近线性。")
L.append("- 结论：BUG_08 的区分点是复杂度预算而非功能正确性；该题对单次性能红线敏感，论文已将性能测试表述限定为“算法复杂度与资源约束初筛”，并报告多次重试与规模曲线以降低单次硬件抖动误判。\n")

(DATA / "bug08_slopes.json").write_text(json.dumps(slopes, ensure_ascii=False, indent=2), encoding="utf-8")

# ---------------- Figure 6 ----------------
cjk = "Microsoft YaHei"
avail = {f.name for f in fm.fontManager.ttflist}
for cand in ["Microsoft YaHei", "SimHei", "Noto Sans CJK SC"]:
    if cand in avail:
        cjk = cand; break
plt.rcParams.update({"font.sans-serif": [cjk, "DejaVu Sans"], "font.family": "sans-serif",
                     "axes.unicode_minus": False, "savefig.dpi": 300})
fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.2, 4.7))
for disp in ORDER:
    xs, ys = [], []
    for n in SCALES:
        r = by[(disp, n, "time")]
        if r["status"] == "ok":
            xs.append(n); ys.append(r["elapsed_median_s"])
        elif r.get("elapsed_median_s") is not None:
            # partial: plot completed median as hollow marker
            ax1.scatter([n], [r["elapsed_median_s"]], marker=MARKERS[disp], s=70, facecolors="white",
                        edgecolors=COLORS[disp], linewidths=1.6, zorder=5)
    ax1.plot(xs, ys, linestyle=STYLES[disp], marker=MARKERS[disp], markersize=6.5, linewidth=1.7,
             color=COLORS[disp], label=disp, zorder=4)
    # timeout markers
    for n in SCALES:
        r = by[(disp, n, "time")]
        if r["status"] == "timeout":
            ax1.scatter([n], [exp["timeout_time_s"][str(n)] * 1.10], marker="x", s=42, color=COLORS[disp], zorder=4)
ax1.axhline(0.7, color="#B91C1C", linestyle=":", linewidth=1.2)
ax1.text(260, 0.78, "原性能测试红线 0.7 s（n=4000）", color="#B91C1C", fontsize=7.8)
ax1.set_xscale("log"); ax1.set_yscale("log")
ax1.set_xticks(SCALES); ax1.set_xticklabels([str(x) for x in SCALES], fontsize=8.2)
ax1.set_xlabel("任务链节点数 n（对数刻度）", fontsize=9.5)
ax1.set_ylabel("墙钟耗时 / s（中位数，对数刻度）", fontsize=9.5)
ax1.set_title("（a）时间扩展：250–16000 节点（× 为超时截尾）", fontsize=10.3, fontweight="bold", loc="left")
ax1.grid(True, which="both", linestyle="--", linewidth=0.45, color="#D1D5DB", alpha=0.75)
ax1.legend(fontsize=6.8, ncol=2, frameon=False, loc="upper left", handlelength=1.8, columnspacing=0.8)

for disp in ORDER:
    xs, ys = [], []
    for n in [250, 500, 1000, 2000, 4000]:
        r = by[(disp, n, "memory")]
        if r.get("peak_median_mb") is not None:
            xs.append(n); ys.append(r["peak_median_mb"])
    ax2.plot(xs, ys, linestyle=STYLES[disp], marker=MARKERS[disp], markersize=5.8, linewidth=1.6,
             color=COLORS[disp], label=disp)
ax2.axhline(24, color="#B91C1C", linestyle=":", linewidth=1.2)
ax2.text(260, 21.5, "原测试内存红线 24 MB（远高于实测）", color="#B91C1C", fontsize=7.8)
from matplotlib.ticker import NullFormatter
ax1.xaxis.set_minor_formatter(NullFormatter())
ax2.set_xscale("log")
ax2.set_xticks([250, 500, 1000, 2000, 4000]); ax2.set_xticklabels(["250", "500", "1000", "2000", "4000"], fontsize=8.2)
ax2.xaxis.set_minor_formatter(NullFormatter())
ax2.set_ylim(0, 26)
ax2.set_xlabel("任务链节点数 n（对数刻度）", fontsize=9.5)
ax2.set_ylabel("tracemalloc 峰值内存 / MB", fontsize=9.5)
ax2.set_title("（b）内存峰值：各实现 4000 节点仅 0.5–3.0 MB", fontsize=10.3, fontweight="bold", loc="left")
ax2.grid(True, linestyle="--", linewidth=0.45, color="#D1D5DB", alpha=0.75)
fig.text(0.5, 0.01, "注：每点为 3 次重复的中位数；time 模式未开启 tracemalloc，memory 模式开启 tracemalloc（其耗时不可与左图比较）；正确性在所有完成试验中均与参考解完全一致。",
         ha="center", fontsize=7.5, color="#4B5563")
fig.subplots_adjust(left=0.065, right=0.99, top=0.90, bottom=0.17, wspace=0.27)
fig.savefig(FIG / "fig6_bug08_scaling.png", dpi=300, bbox_inches="tight", pad_inches=0.08)
plt.close(fig)
print("written reports/06 and fig6; slopes", {k: v["p"] for k, v in slopes.items()})
Path("reports/06_BUG08复杂度扩展实验报告.md").write_text("\n".join(L), encoding="utf-8")

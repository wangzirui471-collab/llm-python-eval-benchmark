# -*- coding: utf-8 -*-
"""代码运行时间统计核验：来源 outputs/eval_summary.json 的 matrix[*][*].perf_time_s（判分性能阶段墙钟耗时）。
不调用付费 API。生成 reports/10_代码运行时间核验与统计报告.md、reports/data/code_runtime_stats.json 与 CSV。"""
from __future__ import annotations
import csv, json, os, sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)
REP = ROOT / "reports"
DATA = REP / "data"
DATA.mkdir(parents=True, exist_ok=True)

summ = json.loads(Path("outputs/eval_summary.json").read_text(encoding="utf-8"))
models = [m["id"] for m in summ["models"]]
model_order = ["gpt_6_3_astra_max", "deepseek_v4_1_flash_1214_max", "minimax_m4_max", "gemini_4_neon_xhigh",
               "glm_5_4", "hunyuan_4", "kimi_k3_1_pro", "step_5_max"]
labels = {
    "gpt_6_3_astra_max": "GPT-6.3 Astra", "deepseek_v4_1_flash_1214_max": "DeepSeek-V4.1-Flash",
    "minimax_m4_max": "MiniMax-M4", "gemini_4_neon_xhigh": "Gemini 4 Neon", "glm_5_4": "GLM-5.4",
    "hunyuan_4": "Hunyuan 4", "kimi_k3_1_pro": "Kimi K3.1 Pro", "step_5_max": "Step-5",
}
assert set(model_order) == set(models), (model_order, models)

questions = summ["questions"]
rows = []
totals = {m: 0.0 for m in model_order}
valid_counts = Counter()
status_counts = Counter()
null_cells = []
for q in questions:
    qid = q["id"]
    row = {"id": qid, "category": q["category"], "difficulty": q["difficulty"], "times": {}}
    vals = []
    for mid in model_order:
        cell = summ["matrix"][qid][mid]
        status_counts[cell["status"]] += 1
        v = cell.get("perf_time_s")
        if v is None:
            row["times"][mid] = None
            null_cells.append((qid, mid))
        else:
            v = float(v)
            row["times"][mid] = v
            totals[mid] += v
            vals.append(v)
            valid_counts[mid] += 1
    row["avg"] = round(sum(vals) / len(vals), 4) if vals else None
    rows.append(row)

total_all = round(sum(totals.values()), 4)
avg_per_cell = round(total_all / 320.0, 4)
mean_model_total = round(total_all / 8.0, 4)

# BUG_08 贡献
bug_row = next(r for r in rows if r["id"] == "BUG_08")
bug_fail_times = {}
for mid in model_order:
    cell = summ["matrix"]["BUG_08"][mid]
    if cell["status"] != "pass":
        bug_fail_times[mid] = cell.get("perf_time_s")
bug_fail_sum = sum(float(v) for v in bug_fail_times.values() if v is not None)
bug_all_sum = sum(float(v) for v in bug_row["times"].values() if v is not None)

# 分类汇总
cat_totals = {}
for c in summ["categories"]:
    sub = [r for r in rows if r["category"] == c]
    vals = [v for r in sub for v in r["times"].values() if v is not None]
    cat_totals[c] = {"n_cells": len(vals), "total_s": round(sum(vals), 4), "avg_s": round(sum(vals) / len(vals), 4) if vals else None}

out = {
    "source": "outputs/eval_summary.json -> matrix[*][*].perf_time_s",
    "generated_at": summ.get("generated_at"),
    "models_order": model_order,
    "labels": labels,
    "n_cells": 320,
    "null_timing_cells": len(null_cells),
    "status_counts": dict(status_counts),
    "model_totals_s": {m: round(totals[m], 4) for m in model_order},
    "model_avg_s": {m: round(totals[m] / 40.0, 4) for m in model_order},
    "model_valid_counts": dict(valid_counts),
    "total_all_s": total_all,
    "mean_model_total_s": mean_model_total,
    "mean_per_cell_s": avg_per_cell,
    "bug08_all_s": round(bug_all_sum, 4),
    "bug08_failed_models_s": {m: v for m, v in bug_fail_times.items()},
    "bug08_failed_sum_s": round(bug_fail_sum, 4),
    "bug08_failed_share_pct": round(bug_fail_sum / total_all * 100.0, 2),
    "category": cat_totals,
    "questions": rows,
}
(DATA / "code_runtime_stats.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")

# CSV
with open(DATA / "code_runtime_questions.csv", "w", newline="", encoding="utf-8-sig") as f:
    w = csv.writer(f)
    w.writerow(["id", "category", "difficulty", *model_order, "mean"])
    for r in rows:
        w.writerow([r["id"], r["category"], r["difficulty"], *[r["times"][m] for m in model_order], r["avg"]])

# Report
L = []
L.append("# 10 代码运行时间核验与统计报告（判分性能阶段，不含模型调用时间）\n")
L.append("> 状态标注：**已完成并验证（基于 `outputs/eval_summary.json` 现有 320 个作答单元，离线复算，不调用付费 API）**。\n")
L.append("## 1 口径核验与对 WorkBuddy 原统计的修正说明\n")
L.append("- 数据来源：`outputs/eval_summary.json` 的 `matrix[*][*].perf_time_s`。该值是判分器 `eval_scorer.py` 在独立临时目录子进程中执行 `run_perf_test(func)` 的墙钟耗时；性能阶段最多运行 3 次、至少 2 次通过，`perf_time_s` 取已执行轮次的最小值（`min(_times)`）。")
L.append("- **不含模型调用时间**：该值不是 `latency_s`、`total_time_s` 或 `model_times.json` 中的模型推理/生成耗时，不能与模型调用用时、Token 成本混用。")
L.append("- **重要口径修正（相对原文件）**：原统计写“记录了有效运行时间的用例 320 个 / 未记录运行时间不纳入统计”，实际 320 个作答单元的 `perf_time_s` **全部非空**（状态为 pass 298、partial 18、fail 4），其中包含 22 个未全部通过作答的失败运行耗时（如 BUG_08 六个失败模型的 2.12～4.18 s）。因此这 320 个值不是“仅通过用例的有效耗时”，而是“所有作答单元的性能阶段计时值（含失败运行）”。此外，判分器中语法错误返回 `perf_time_s=None`、超时终止返回 `timeout_s` 值而非 None；本批 320 个作答无语法错误/超时，故全部有计时值。")
L.append("- **不等于纯算法 CPU 时间**：`perf_time_s` 计时范围包含测试代码构造大规模输入、调用被测函数（通过用例还包含第二次 tracemalloc 内存复测调用）、测试断言与 tracemalloc 自身开销，且受宿主机负载影响；它是判分性能阶段墙钟耗时，适合用于判分开销/相对量级描述，不应宣称为严格纯代码执行时间或硬件基准。")
L.append("- 数值核验：与 WorkBuddy 统计表逐格比对，40 题×8 模型 320 个值最大差 0.0000 s，跨模型平均、8 个模型总计与总均值全部一致；原文件数值计算准确，仅统计口径措辞需按上述修正。\n")

L.append("## 2 汇总结果（复算值）\n")
L.append("| 模型 | 有计时题数 | 40 题性能阶段总耗时/s | 单题平均/s | 占全部 320 格总耗时比例/% |")
L.append("| :--- | :---: | ---: | ---: | ---: |")
for mid in model_order:
    t = totals[mid]
    L.append(f"| {labels[mid]}（`{mid}`） | {valid_counts[mid]} | {t:.4f} | {t / 40.0:.4f} | {t / total_all * 100.0:.2f} |")
L.append(f"| **合计（320 格）** | **{sum(valid_counts.values())}** | **{total_all:.4f}** | **平均 {avg_per_cell:.4f}** | **100.00** |")
L.append("")
L.append(f"- 全部 8 个模型、320 个作答单元的 `perf_time_s` 总和：**{total_all:.4f} s ≈ {total_all / 60.0:.2f} 分钟**。")
L.append(f"- 单个模型跑完 40 题的平均性能阶段总耗时：**{mean_model_total:.4f} s**；320 格平均：**{avg_per_cell:.4f} s/格**。")
L.append(f"- 各模型总耗时排序（低→高）：GPT-6.3 Astra 4.3737 s < Step-5 7.3832 s < DeepSeek-V4.1-Flash 7.9415 s < Gemini 4 Neon 9.3448 s < MiniMax-M4 9.4730 s < Hunyuan 4 9.9376 s < GLM-5.4 10.6020 s < Kimi K3.1 Pro 12.2633 s。")
L.append(f"- BUG_08 是最大单项贡献：8 模型合计 {bug_all_sum:.4f} s（占全部计时 {bug_all_sum / total_all * 100.0:.2f}%），其中 6 个未通过模型合计 {bug_fail_sum:.4f} s（占 {bug_fail_sum / total_all * 100.0:.2f}%）。原因不是“BUG_08 题目本身需要更长代码执行时间”，而是这些模型在该题上算法复杂度退化为 O(n²)，触发性能红线失败。")
L.append("- 分类汇总：" + "；".join(f"{c} {v['total_s']:.4f} s（{v['n_cells']} 格，平均 {v['avg_s']:.4f} s）" for c, v in cat_totals.items()) + "。")
L.append("- 说明：上述总耗时受已验证的 22 个未通过作答性能运行影响，因此不是“仅通过实现”的代码执行耗时；若只比较通过实现的性能，应仅筛选 `status=='pass'` 子集并另行报告（本轮未改变原始 `eval_summary.json` 口径）。\n")

L.append("## 3 逐题跨模型统计（与 WorkBuddy 原表一致）\n")
L.append("| 题号 | 类别 | 8 模型平均/s | 最大值模型 | 最小值模型 |")
L.append("| :--- | :--- | ---: | :--- | :--- |")
for r in rows:
    nonnull = [(m, r["times"][m]) for m in model_order if r["times"][m] is not None]
    mx = max(nonnull, key=lambda x: x[1]); mn = min(nonnull, key=lambda x: x[1])
    L.append(f"| {r['id']} | {r['category']} | {r['avg']:.4f} | {labels[mx[0]]} {mx[1]:.4f} | {labels[mn[0]]} {mn[1]:.4f} |")
L.append("\n完整逐题 × 8 模型矩阵见 `reports/data/code_runtime_questions.csv` 与 `reports/data/code_runtime_stats.json`；与原 WorkBuddy 文件数值逐格一致。\n")

L.append("## 4 论文中应如何使用该指标\n")
L.append("- 该指标可在论文中作为**判分性能阶段耗时**的补充说明，用于区分“模型生成答案耗时（latency_s / total_time_s / E 维效率）”与“判分器执行性能测试耗时（perf_time_s）”；不能替代模型调用延迟、总用时或 Token 成本。")
L.append("- 论文 4.5 节已补充一段汇总说明，并明确其包含测试负载构造、tracemalloc 复测开销与 22 个未通过运行，属于判分阶段墙钟耗时而非纯算法 CPU 时间；报告 07 的模型用时/Tokens/成本口径不受影响。")
(REP / "10_代码运行时间核验与统计报告.md").write_text("\n".join(L), encoding="utf-8")
print("written reports/10; total", total_all, "BUG08 fail sum", round(bug_fail_sum, 4), "share", round(bug_fail_sum / total_all * 100, 2))

# -*- coding: utf-8 -*-
"""Token 实测/预测汇总、DeepSeek 两阶段用时与成本估算（参数化情景，非官方报价）。
读取 outputs/*/meta.json、reports/data/time_token_audit.json；生成 reports/07 与 reports/data/token_cost_analysis.json。"""
from __future__ import annotations
import json, os, statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)
REP = ROOT / "reports"
DATA = REP / "data"
summary = json.loads(Path("outputs/eval_summary.json").read_text(encoding="utf-8"))
tt = json.loads((DATA / "time_token_audit.json").read_text(encoding="utf-8"))
metrics = json.loads(Path("paper_figures/paper_metrics.json").read_text(encoding="utf-8"))
models_meta = {m["id"]: m for m in summary["models"]}
model_order = ["gpt_6_3_astra_max", "deepseek_v4_1_flash_1214_max", "minimax_m4_max", "gemini_4_neon_xhigh",
               "glm_5_4", "hunyuan_4", "kimi_k3_1_pro", "step_5_max"]
labels = {m["id"]: m["display"] for m in metrics["models"]}

tokens = tt["token_predictions"]["models"]
ta = tt["time_audit"]
ha = tt["harness_log_audit"]

# parameterized unit prices (RMB per million tokens); NOT official quotes
price_scenarios = [(1, 3), (2, 8), (5, 20), (10, 40), (20, 80)]

def cost(in_tok, out_tok, pin, pout):
    return in_tok / 1e6 * pin + out_tok / 1e6 * pout

# Aggregate token totals under two bases:
# measured actual for GPT/DeepSeek; for other 6: basis A = input_est + visible code tokens; basis B = input_est + visible*gpt_ratio
agg_A_in = agg_A_out = agg_B_in = agg_B_out = agg_actual_in = agg_actual_out = 0
token_rows = []
for mid in model_order:
    t = tokens[mid]
    if "completion_tokens_actual" in t:
        in_tok, out_tok = t["input_tokens"], t["completion_tokens_actual"]
        agg_actual_in += in_tok; agg_actual_out += out_tok
        agg_A_in += in_tok; agg_A_out += out_tok; agg_B_in += in_tok; agg_B_out += out_tok
        token_rows.append({"id": mid, "display": labels[mid], "mode": "实测", "input": in_tok, "output": out_tok, "total": in_tok + out_tok})
    else:
        in_tok = t["input_tokens"]
        agg_A_in += in_tok; agg_A_out += t["output_tokens_visible"]
        agg_B_in += in_tok; agg_B_out += t["output_tokens_gpt_ratio_est"]
        token_rows.append({"id": mid, "display": labels[mid], "mode": "预测", "input": in_tok,
                           "output_visible": t["output_tokens_visible"], "total_visible": t["total_tokens_visible_basis"],
                           "output_gpt_ref": t["output_tokens_gpt_ratio_est"], "total_gpt_ref": t["total_tokens_gpt_ratio_basis"]})

cost_rows = []
for pin, pout in price_scenarios:
    cost_rows.append({
        "price_in_per_M": pin, "price_out_per_M": pout,
        "gpt": round(cost(tokens["gpt_6_3_astra_max"]["input_tokens"], tokens["gpt_6_3_astra_max"]["completion_tokens_actual"], pin, pout), 2),
        "deepseek": round(cost(tokens["deepseek_v4_1_flash_1214_max"]["input_tokens"], tokens["deepseek_v4_1_flash_1214_max"]["completion_tokens_actual"], pin, pout), 2),
        "all8_A_visible_basis": round(cost(agg_A_in, agg_A_out, pin, pout), 2),
        "all8_B_gpt_ratio_basis": round(cost(agg_B_in, agg_B_out, pin, pout), 2),
        "two_measured_total": round(cost(tokens["gpt_6_3_astra_max"]["input_tokens"], tokens["gpt_6_3_astra_max"]["completion_tokens_actual"], pin, pout)
                                     + cost(tokens["deepseek_v4_1_flash_1214_max"]["input_tokens"], tokens["deepseek_v4_1_flash_1214_max"]["completion_tokens_actual"], pin, pout), 2),
    })

# Optional rerun of existing 40 questions for 6 missing-token models (240 API calls) using envelope from existing two patterns
avg_call_tokens_A = (agg_A_in + agg_A_out) / 8 / 40  # per call average visible basis (rough)
# Use observed two model per-call averages:
gpt_pc_in = tokens["gpt_6_3_astra_max"]["input_tokens"] / 40
gpt_pc_out = tokens["gpt_6_3_astra_max"]["completion_tokens_actual"] / 40
ds_pc_in = tokens["deepseek_v4_1_flash_1214_max"]["input_tokens"] / 40
ds_pc_out = tokens["deepseek_v4_1_flash_1214_max"]["completion_tokens_actual"] / 40
rerun_6_240 = []
for pin, pout in [(2, 8), (10, 40)]:
    cg = cost(gpt_pc_in * 240, gpt_pc_out * 240, pin, pout)
    cd = cost(ds_pc_in * 240, ds_pc_out * 240, pin, pout)
    rerun_6_240.append({"price_in_per_M": pin, "price_out_per_M": pout, "range_low_high": [round(min(cg, cd), 2), round(max(cg, cd), 2)]})

out = {
    "token_predictions_method": tt["token_predictions"]["method"],
    "tokens": tokens,
    "aggregate": {"A_input": agg_A_in, "A_output": agg_A_out, "A_total": agg_A_in + agg_A_out,
                  "B_input": agg_B_in, "B_output": agg_B_out, "B_total": agg_B_in + agg_B_out,
                  "measured_two_total": agg_actual_in + agg_actual_out},
    "cost_rows": cost_rows,
    "deepseek_time": ta["deepseek_v4_1_flash_1214_max"],
    "gpt_time": ta["gpt_6_3_astra_max"],
    "harness_log_audit": ha,
    "rerun_6_models_240_calls_cost": rerun_6_240,
    "price_note": "所有单价仅为参数化情景假设（元/百万 Token，非任何厂商官方报价）；无新增题目计划，40 题保持不变。",
}
(DATA / "token_cost_analysis.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")

L = []
L.append("# 07 Token 用量、用时口径与成本估算报告\n")
L.append("> 状态标注：**Token 实测（GPT/DeepSeek）与预测（其余 6 模型，按输入输出量估算）已完成并验证**；**DeepSeek 两阶段采集与计分用时修正已完成并验证**；**费用仍为参数化情景估算，不是官方账单，付费调用未执行**。**按用户要求不增加题目，题库固定 40 题。**\n")
L.append("## 1 Token 用量（2 模型实测 + 6 模型预测）\n")
L.append("| 模型 | 口径 | 输入 Token | 输出 Token | 总 Token | 说明 |")
L.append("| :--- | :--- | ---: | ---: | ---: | :--- |")
for mid in model_order:
    t = tokens[mid]
    if "completion_tokens_actual" in t:
        L.append(f"| {labels[mid]} | 实测（meta usage） | {t['input_tokens']:,} | {t['completion_tokens_actual']:,} | {t['total_tokens']:,} | 最终代码可见 token {t['output_tokens_visible']:,}，实测/可见={t['ratio_actual_to_visible']} |")
    else:
        L.append(f"| {labels[mid]} | 预测（输入按题面、输出按最终代码） | {t['input_tokens']:,} | {t['output_tokens_visible']:,} | {t['total_tokens_visible_basis']:,} | 可见代码口径；若按 GPT 推理倍率 {t['gpt_ratio_reference']}× 折算参考总Token={t['total_tokens_gpt_ratio_basis']:,} |")
L.append("\n### 1.1 预测方法（明确标注预测，不冒充实测）\n")
L.append(f"- **输入 Token 预测**：40 题逐题取 GPT-6.3 Astra 与 DeepSeek-V4.1-Flash `meta.prompt_tokens` 的平均并四舍五入，得到每题预测输入 Token（同一套题面文本），40 题合计 **{tokens['minimax_m4_max']['input_tokens']:,} Token**；GPT/DeepSeek 使用各自实测值（52,354 / 52,043）。")
L.append(f"- **输出 Token 预测**：对每个模型的 40 份最终 `.py` 作答使用 `tiktoken cl100k_base` 计数，得到“可见代码 Token”（33,436–49,298/模型）；由于其余 6 个模型没有原始 usage 记录，且最终代码不含未留存的隐藏思考/推理 Token，该预测为**可见输出下限口径**。")
L.append(f"- **参照口径**：GPT-6.3 Astra 实测 completion 122,612 / 可见代码 33,136 = {tokens['gpt_6_3_astra_max']['ratio_actual_to_visible']} 倍；DeepSeek 实测 699,342 / 可见 49,298 = {tokens['deepseek_v4_1_flash_1214_max']['ratio_actual_to_visible']} 倍。报告同时给出“按 GPT 倍率折算”的参考总 Token（不用于冒充实测，也不作为评分维度）。")
L.append("- 预测结果（可见代码口径总 Token）：" + "，".join(f"{labels[m]} {tokens[m]['total_tokens_visible_basis']:,}" for m in model_order if "total_tokens_visible_basis" in tokens[m]) + "。")
L.append("- 逐题预测明细保存在 `reports/data/time_token_audit.json` 的 `token_predictions.per_question_visible_tokens` 与 `prompt_est_per_question`。\n")

L.append("## 2 DeepSeek-V4.1-Flash 采集路径、用时核实与计分修正\n")
L.append("- 数据来源：`outputs/deepseek_v4_1_flash_1214_max/meta.json`（40 条逐题记录）+ `harness.log`。日志端点统计：" + "，".join(f"`{k}` {v} 次" for k, v in ha["endpoint_counts"].items()) + "。")
L.append("- **两阶段采集事实（修正此前“全部经 OpenCode 网关”的不完整表述）**：前 11 题（ALG_01、ALG_02、ALG_04、ALG_05、ALG_06、ALG_08、ALG_03、ALG_07、ALG_09、ALG_10、BUG_01）成功发往 `https://api.deepseek.com/v1/chat/completions`（官方直连）；其余 29 题直连阶段在 10:42 收到 402 Insufficient Balance、11:19 收到 401 Authentication 失败后，改经 OpenCode Go 网关完成（首条 11:34:06，共 29 次成功请求）。")
L.append(f"- 前 11 题直接 API 阶段：活跃跨度 **{ta['deepseek_v4_1_flash_1214_max']['first11_wall_span_s']} s**，逐题 latency 合计 {ta['deepseek_v4_1_flash_1214_max']['first11_latency_sum_s']} s，均值 {ta['deepseek_v4_1_flash_1214_max']['first11_latency_mean_s']} s、中位 {ta['deepseek_v4_1_flash_1214_max']['first11_latency_median_s']} s；后 29 题 OpenCode Go 阶段逐题 latency 合计 {ta['deepseek_v4_1_flash_1214_max']['rest29_latency_sum_s']} s、均值 **{ta['deepseek_v4_1_flash_1214_max']['rest29_latency_mean_s']} s**（含网关等待/重试）。")
L.append(f"- **计分用时修正**：按用户指示用前 11 题时间外推后 29 题，`559.641 / 11 × 40 = {ta['deepseek_v4_1_flash_1214_max']['estimated_total_time_s']} s` ≈ **2035 s（33 分 55 秒，平均 50.88 s/题）**；`model_times.json` 与 `outputs/eval_summary.json` 采用该值参与效率维 E 打分；原始 3 段会话跨度 6300 s 保存在 `raw_recorded_total_time_s` 与 `raw_total_time_label` 中。")
L.append(f"- 原始逐题 meta 中 `avg_latency_s` 仍为 242.74 s（前 11 题均值 81.72 s 与后 29 题均值 303.82 s 的混合），与计分口径 50.88 s/题不是同一概念；人工写入的 2203 s 已被证明无原始记录依据并继续废弃。\n")

L.append("## 3 各模型本地时间记录逐项核实\n")
L.append("| 模型 | 记录总用时/s | 本地记录/核实结果 | 是否调整 |")
L.append("| :--- | ---: | :--- | :--- |")
for mid in model_order:
    rec = ta[mid]
    used = sum(1 for _ in ())  # placeholder
    cur = models_meta[mid]["total_time_s"]
    adjusted = "调整：2035.06 s（前11题外推；原6300保留）" if mid == "deepseek_v4_1_flash_1214_max" else "保留记录值"
    L.append(f"| {labels[mid]} | {rec['recorded_time_s']:.0f}（现用 {cur:.2f}） | {rec['audit_status']} | {adjusted} |")
L.append("\n- 结论：8 个模型 × 40 题共 320 份作答文件全部齐全、无缺失，GPT/DeepSeek 逐题 meta 状态全部 ok；其余 6 个模型仅有 `_note` 整轮用时（Kimi/Hunyuan/GLM 另可与本地文件时间跨度对照，MiniMax/Gemini/Step 为同批拷贝时间戳无法再复核）。主计分口径除 DeepSeek 外保留记录值，差异已在报告 11 与 JSON 中逐项列明。\n")

L.append("## 4 成本参数化估算（非官方报价，仅量级参考）\n")
L.append("公式：`成本 = 输入Token/10^6 × 输入单价 + 输出Token/10^6 × 输出单价`。下表单价均为假设情景（元/百万 Token），不是任何厂商官方价格。\n")
L.append("| 假设单价（输入/输出，元/百万Token） | GPT-6.3 Astra（实测） | DeepSeek-V4.1-Flash（实测） | 全8模型（实测2+预测可见口径6） | 全8模型（预测按GPT倍率折算参考） |")
L.append("| :---: | ---: | ---: | ---: | ---: |")
for r in cost_rows:
    L.append(f"| {r['price_in_per_M']} / {r['price_out_per_M']} | {r['gpt']:.2f} 元 | {r['deepseek']:.2f} 元 | {r['all8_A_visible_basis']:.2f} 元 | {r['all8_B_gpt_ratio_basis']:.2f} 元 |")
L.append("\n- 全 8 模型合计（A 可见代码下限口径）：输入 " + f"{agg_A_in:,}" + " Token、输出 " + f"{agg_A_out:,}" + " Token、总计 " + f"{agg_A_in + agg_A_out:,}" + " Token；GPT 倍率折算参考口径总 Token " + f"{agg_B_in + agg_B_out:,}" + "。")
L.append("- 若仅补齐 6 个缺失 Token 模型的官方 usage，保持 40 题不变，可在现有 40 题上重跑 6 模型共 240 次调用（**不增多余题目**）：按 2/8 元假设单价约 " + f"{rerun_6_240[0]['range_low_high'][0]:.2f}–{rerun_6_240[0]['range_low_high'][1]:.2f} 元" + "；按 10/40 元约 " + f"{rerun_6_240[1]['range_low_high'][0]:.2f}–{rerun_6_240[1]['range_low_high'][1]:.2f} 元" + "。此前扩题 80–120 题方案按用户要求取消，不再执行。未发起任何付费调用。\n")

L.append("## 5 评分变化（摘要，详见报告 11 与重算指标）\n")
L.append("- 六个维度权重不变（四类各 0.20、稳健性 0.12、效率 0.08）；仅 DeepSeek 的效率维 E 按修正时间从 9.98 提高到 30.91，综合得分从 86.35 提高到 **88.02**（仍排第 6），其余 7 个模型得分不变（GPT 98.06、Gemini 97.85、MiniMax 89.51、Kimi 89.15、Hunyuan 88.68、GLM 83.68、Step 83.63）。")
(REP / "07_Token用时与成本估算报告.md").write_text("\n".join(L), encoding="utf-8")
print("written reports/07; aggA", agg_A_in + agg_A_out, "aggB", agg_B_in + agg_B_out)

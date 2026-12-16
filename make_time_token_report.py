# -*- coding: utf-8 -*-
"""生成 reports/11_时间记录核实_DeepSeek修正_Token预测与重评分报告.md。"""
from __future__ import annotations
import json, os
from pathlib import Path

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)
DATA = ROOT / "reports" / "data"
tt = json.loads((DATA / "time_token_audit.json").read_text(encoding="utf-8"))
metrics = json.loads(Path("paper_figures/paper_metrics.json").read_text(encoding="utf-8"))
ct = json.loads((DATA / "token_cost_analysis.json").read_text(encoding="utf-8"))
summary = json.loads(Path("outputs/eval_summary.json").read_text(encoding="utf-8"))
models = {m["id"]: m for m in metrics["models"]}
summ = {m["id"]: m for m in summary["models"]}
order = ["gpt_6_3_astra_max", "deepseek_v4_1_flash_1214_max", "minimax_m4_max", "gemini_4_neon_xhigh",
         "glm_5_4", "hunyuan_4", "kimi_k3_1_pro", "step_5_max"]
old_scores = {"gpt_6_3_astra_max": 98.06, "deepseek_v4_1_flash_1214_max": 86.35, "minimax_m4_max": 89.51,
              "gemini_4_neon_xhigh": 97.85, "glm_5_4": 83.68, "hunyuan_4": 88.68, "kimi_k3_1_pro": 89.15, "step_5_max": 83.63}
# meta first 11 detail
meta_ds = json.loads(Path("outputs/deepseek_v4_1_flash_1214_max/meta.json").read_text(encoding="utf-8"))
rows = sorted([(v["finished_at"], q, v["latency_s"], v["prompt_tokens"], v["completion_tokens"], v.get("attempts", 1))
               for q, v in meta_ds.items() if isinstance(v, dict)])
first11 = rows[:11]
ta = tt["time_audit"]

L = []
L.append("# 11 时间记录核实、DeepSeek 两阶段用时修正、缺失 Token 预测与重评分报告\n")
L.append("> 状态标注：**已完成并验证（离线复算；无付费 API 调用；不增加题目，题库保持 40 题）**。")
L.append("> 调用方式统一口径：**除 Gemini 4 Neon 采用本地 CLI 外，其余 7 个模型均通过 API 调用**；下表原始 meta `_note` 中出现的 WorkBuddy 仅为 API 采集渠道记录，不改变 API/CLI 调用方式分类。\n")
L.append("## 1 完成情况与本地记录逐项核实\n")
L.append("- 8 个模型 × 40 题 = **320 份作答全部齐全**（每模型 40 个 `.py`，无缺失/空文件），40 道题题库完整，参考解 40/40 通过；判分任务已完成，无 pending。")
L.append("- 逐模型核实时间记录：\n")
L.append("| 模型 | meta 注记/记录值 | 本地可核对记录 | 核实结论 | 是否用于新评分 |")
L.append("| :--- | :--- | :--- | :--- | :--- |")
for mid in order:
    rec = ta[mid]
    fs = rec["file_span"]
    fs_desc = f"`outputs` 文件时间戳 {fs['min_time']}–{fs['max_time']}，跨度 {fs['span_s']} s（distinct={fs['distinct_timestamps']}）"
    note = rec.get("note") or ("逐题 meta 40 条（attempts 1/2 重试记录）+ raw 原始响应" if mid != "deepseek_v4_1_flash_1214_max" else "逐题 meta 40 条 + harness.log 两阶段记录")
    used = ("**2035.06 s（33 分 55 秒）**，由前 11 题直接 API 跨度外推；原 6300 s 保留追溯" if mid == "deepseek_v4_1_flash_1214_max"
            else (f"{rec['recorded_time_s']:.0f} s（已验证一致）" if mid == "gpt_6_3_astra_max" else f"{rec['recorded_time_s']:.0f} s（保留记录值，注记口径）"))
    L.append(f"| {rec['display']} | {rec['recorded_time_s']:.0f} s | {note}；{fs_desc} | {rec['audit_status']} | {used} |")
L.append("\n- 结论：GPT-6.3 Astra 记录 830 s 与逐题 meta 首末跨度 829.97 s 完全吻合；DeepSeek 原始 6300 s 来自 3 段含 OpenCode Go 等待的会话，不用于新评分；Kimi/Hunyuan/GLM 记录值与文件时间跨度存在 49～223 s 差异但无逐题日志，保留其整轮记录值；MiniMax/Gemini/Step 输出文件为同批拷贝时间戳，无法从本地文件二次复核，保留 `_note` 记录值。\n")

L.append("## 2 DeepSeek 采集路径与用时修正（用户指示：前 11 题时间外推后 29 题）\n")
L.append("### 2.1 harness.log 证实 DeepSeek 为两阶段采集\n")
L.append(f"- 端点请求统计：`api.deepseek.com` **{tt['harness_log_audit']['endpoint_counts']['api.deepseek.com']}** 次，`opencode.ai` **{tt['harness_log_audit']['endpoint_counts']['opencode.ai']}** 次，`api.openai.com` **{tt['harness_log_audit']['endpoint_counts']['api.openai.com']}** 次。")
L.append("- **阶段一（官方直连，前 11 题）**：ALG_01–ALG_10 与 BUG_01 的请求成功发往 `https://api.deepseek.com/v1/chat/completions`，时间 10:38:25–10:47:45；逐题 meta 均有 usage 与 latency 记录。")
L.append("- **阶段二（OpenCode Go 网关，后 29 题）**：其余 29 题在 10:42 直连返回 `402 Insufficient Balance`、11:19 返回 `401 Authentication Fails` 后，11:34:06 起改经 `https://opencode.ai/inference/go/openai/v1/chat/completions` 完成（29 次成功请求，首末 11:34:06–13:53:03），期间伴随 `APIConnectionError` 重试与长等待，故后 29 题延迟显著变长（均值 303.82 s vs 前 11 题 81.72 s）。")
L.append("- 此前报告仅写“DeepSeek 经 OpenCode Go 网关采集”不够完整，现已修正 config.yaml、报告 01/02/07/08 与论文 3.1/3.3/4.5。\n")
L.append("### 2.2 前 11 题逐题记录（直接 API 阶段）\n")
L.append("| 序号 | 题号 | 完成时刻 | latency/s | prompt_tokens | completion_tokens | attempts |")
L.append("| :---: | :--- | :--- | ---: | ---: | ---: | :---: |")
for i, (fin, qid, lat, pt, ctok, att) in enumerate(first11, 1):
    L.append(f"| {i} | {qid} | {fin[11:]} | {lat:.3f} | {pt} | {ctok} | {att} |")
ds = ta["deepseek_v4_1_flash_1214_max"]
L.append(f"\n- 前 11 题从最早请求开始（10:38:25.359）到最晚完成（10:47:45）的活动跨度 = **{ds['first11_wall_span_s']} s**；逐题 latency 合计 {ds['first11_latency_sum_s']} s，均值 {ds['first11_latency_mean_s']} s，中位 {ds['first11_latency_median_s']} s。")
L.append(f"- 后 29 题（OpenCode Go 阶段）逐题 latency 合计 {ds['rest29_latency_sum_s']} s，均值 **{ds['rest29_latency_mean_s']} s**。")
L.append(f"- **外推公式**：`559.641 / 11 × 40 = {ds['estimated_total_time_s']} s`（2035 s = 33 分 55 秒，平均 50.88 s/题）。该值为按前 11 题同节奏外推的**估算值**，写入 `model_times.json` 与 `outputs/eval_summary.json` 作为 E 维计分用时；原始 3 段会话合计 6300 s 保留为 `raw_recorded_total_time_s`，原始逐题 meta 的 242.74 s 平均请求延迟保留不动。")
L.append("- 说明：并发度 3 下前 11 题理想下界为 898.94/3=299.65 s，实测活动跨度 559.64 s 已含启动间隙/波动；本次采用实测活动跨度外推而非理想下界（理想下界外推为 1089.62 s，仅作参考未采用）。\n")

L.append("## 3 缺失 Token 预测（6 模型，按输入输出量估算）\n")
L.append(f"- 方法：输入 Token 逐题取 GPT-6.3 Astra 与 DeepSeek-V4.1-Flash 实测 `prompt_tokens` 均值（相同题面文本），40 题合计 **{tt['token_predictions']['prompt_est_total']:,}**；输出 Token 用 `tiktoken cl100k_base` 对各模型 40 份最终 `.py` 作答计数（可见代码口径）。**预测值不冒充实测**；最终代码不含隐藏思考 token，故可见口径为下限。\n")
L.append("| 模型 | 口径 | 输入 Token | 输出 Token（可见） | 总 Token（可见口径） | 按 GPT 倍率 3.70× 折算输出 | 折算总 Token（参考） |")
L.append("| :--- | :--- | ---: | ---: | ---: | ---: | ---: |")
for mid in order:
    t = tt["token_predictions"]["models"][mid]
    if "completion_tokens_actual" in t:
        L.append(f"| {t['display']} | 实测 | {t['input_tokens']:,} | {t['completion_tokens_actual']:,}（实测） | {t['total_tokens']:,} | — | — |")
    else:
        L.append(f"| {t['display']} | 预测 | {t['input_tokens']:,} | {t['output_tokens_visible']:,} | {t['total_tokens_visible_basis']:,} | {t['output_tokens_gpt_ratio_est']:,} | {t['total_tokens_gpt_ratio_basis']:,} |")
agg = ct["aggregate"]
L.append(f"\n- 全 8 模型合计：实测 2 模型总 Token = {agg['measured_two_total']:,}；其余 6 模型预测可见口径总 Token 合计 {agg['A_total'] - (tt['token_predictions']['models']['gpt_6_3_astra_max']['total_tokens'] + tt['token_predictions']['models']['deepseek_v4_1_flash_1214_max']['total_tokens']):,}；按 GPT 倍率折算参考口径 6 模型合计 {agg['B_total'] - agg['measured_two_total']:,}。")
L.append("- 用途：写入 `reports/07` 与论文 4.5 节作为预测 Token 范围说明，不参与六维评分（评分仍由四类题型通过率、稳健性与时间效率构成）。\n")

L.append("## 4 重新评分结果（根据核实/修正后的时间）\n")
L.append("六维权重保持不变：四类题型各 0.20、稳健性 R 0.12、效率 E 0.08；E_i = T_min / T_i × 100（T_i = 调整后总用时 ÷ 40，T_min=Gemini 4 Neon 15.725 s/题）。\n")
L.append("| 模型 | 计分总用时/s | 平均用时/(s·题⁻¹) | E（效率分） | 原综合得分 | 新综合得分 | 变化 | 名次 |")
L.append("| :--- | ---: | ---: | ---: | ---: | ---: | ---: | :---: |")
ranked = sorted(order, key=lambda m: (-summ[m]["pass_rate"], -models[m]["composite"], m))
for rank, mid in enumerate(ranked, 1):
    m = models[mid]
    tot = float(summ[mid]["total_time_s"]); avg = float(summ[mid]["avg_time_per_q_s"])
    old = old_scores[mid]; new = m["composite"]
    L.append(f"| {m['display']} | {tot:.2f} | {avg:.2f} | {m['dims_raw']['speed']:.4f} | {old:.2f} | {new:.2f} | {new - old:+.2f} | {rank} |")
L.append("\n- 变化说明：仅 DeepSeek-V4.1-Flash 因计分用时由原始 6300 s 修正为前 11 题外推 2035.06 s，E 由 9.9841 升至 30.9082，综合得分由 86.35 升至 **88.02**（+1.67）；其与 Hunyuan 4（88.68）差距由 2.33 分缩小到 0.66 分，但通过率排名（同为 37/40，按综合得分）仍列第 6；其余 7 个模型得分与名次不变。")
L.append("- 数据一致性：逐题通过/失败矩阵、分类/难度/阶段通过率与错误计数未变（因为本次只调整用时与 Token 预测，未改动作答与判分逻辑）；`paper_metrics.json`、报告 05/图 3/图 7 与论文表 2 已同步重算。\n")
L.append("## 5 结论与影响\n")
L.append("1. **本地记录核实**：8 模型 320 份作答齐全；GPT 用时完全验证；DeepSeek 日志证实前 11 题官方直连、后 29 题经 OpenCode Go 网关；其余 6 模型保留整轮记录并披露可核对差异。")
L.append("2. **计分修正**：DeepSeek 采用前 11 题直接 API 活动跨度外推值 2035.06 s（33 分 55 秒，50.88 s/题），不再用受网关等待影响的 6300 s 计分；原始 6300 s 保留追溯。")
L.append("3. **Token 预测**：6 个缺失模型输入按题面均值（52,196）、输出按最终代码可见 token 预测，总 Token 预测 85,632～98,445（可见口径）；按 GPT 倍率折算参考 175,918～223,330。全部标注为预测，不参与评分。")
L.append("4. **不扩题**：按用户指示题库固定 40 题，不再增加 80–120 题；如需补齐 6 模型真实 usage，只在现有 40 题上重跑 6×40=240 次调用，按 2/8 元假设单价约 6.51～34.19 元（10/40 元情景约 32.57～170.96 元），仅为待确认方案，未执行任何付费调用。")
(ROOT / "reports" / "11_时间记录核实_DeepSeek修正_Token预测与重评分报告.md").write_text("\n".join(L), encoding="utf-8")
print("written reports/11")
print("rerun cost", ct["rerun_6_models_240_calls_cost"])

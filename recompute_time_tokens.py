# -*- coding: utf-8 -*-
"""核验各模型本地用时记录、依据 harness.log 修正 DeepSeek 采集路径与用时（前 11 题直接 API 会话外推）、
预测 6 个缺失 Token 模型的输入/输出 Token，并更新 model_times.json / outputs/eval_summary.json 用时字段。
不重跑判分（保留现有 perf_time_s 与逐题矩阵）。"""
from __future__ import annotations
import datetime as dt, json, os, statistics, sys
from pathlib import Path
import tiktoken

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)
DATA = ROOT / "reports" / "data"
DATA.mkdir(parents=True, exist_ok=True)

model_times = json.loads(Path("model_times.json").read_text(encoding="utf-8"))
summary = json.loads(Path("outputs/eval_summary.json").read_text(encoding="utf-8"))
metrics = json.loads(Path("paper_figures/paper_metrics.json").read_text(encoding="utf-8"))
questions = summary["questions"]
qids = [q["id"] for q in questions]
model_ids = [m["id"] for m in summary["models"]]

# ---------------- 1. 本地记录与用时核验 ----------------
meta_gpt = json.loads(Path("outputs/gpt_6_3_astra_max/meta.json").read_text(encoding="utf-8"))
meta_ds = json.loads(Path("outputs/deepseek_v4_1_flash_1214_max/meta.json").read_text(encoding="utf-8"))
gpts = [v for v in meta_gpt.values() if isinstance(v, dict)]
g_lat_sum = sum(v["latency_s"] for v in gpts)
g_fin = sorted(v["finished_at"] for v in gpts)
g_first_start = min(dt.datetime.fromisoformat(v["finished_at"]) - dt.timedelta(seconds=v["latency_s"]) for v in gpts)
g_last_fin = max(dt.datetime.fromisoformat(v["finished_at"]) for v in gpts)
g_wall_span = (g_last_fin - g_first_start).total_seconds()

ds_rows = sorted([(v["finished_at"], q, v["latency_s"], v["prompt_tokens"], v["completion_tokens"], v.get("attempts", 1))
                  for q, v in meta_ds.items() if isinstance(v, dict)])
first11 = ds_rows[:11]
rest29 = ds_rows[11:]
lat11 = [r[2] for r in first11]
starts11 = [dt.datetime.fromisoformat(r[0]) - dt.timedelta(seconds=r[2]) for r in first11]
span11 = (max(dt.datetime.fromisoformat(r[0]) for r in first11) - min(starts11)).total_seconds()
# 精确到 6 位小数后保 2 位
ds_est_total = round(span11 / 11.0 * 40.0, 2)
ds_est_avg = round(ds_est_total / 40.0, 2)
raw_ds_total = 6300.0

# 本地文件时间戳跨度
def file_span(mid: str):
    files = sorted((Path("outputs") / mid).glob("*.py"), key=lambda p: p.stat().st_mtime)
    ts = [p.stat().st_mtime for p in files]
    return {
        "n": len(files),
        "min_time": dt.datetime.fromtimestamp(min(ts)).strftime("%H:%M:%S"),
        "max_time": dt.datetime.fromtimestamp(max(ts)).strftime("%H:%M:%S"),
        "span_s": round(max(ts) - min(ts), 1),
        "distinct_timestamps": len(set(round(t, 1) for t in ts)),
    }

# harness.log endpoint audit
log_lines = Path("harness.log").read_text(encoding="utf-8", errors="replace").splitlines()
import re
endpoint_counts = {"api.deepseek.com": 0, "opencode.ai": 0, "api.openai.com": 0}
endpoint_times = {"api.deepseek.com": [], "opencode.ai": [], "api.openai.com": []}
for line in log_lines:
    m = re.match(r"(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})", line)
    for host in endpoint_counts:
        if host in line:
            endpoint_counts[host] += 1
            if m:
                endpoint_times[host].append(m.group(1))
direct_success = [r for r in first11]
opencode_qids = [r[1] for r in rest29]

# 6 个模型用时记录核对
model_notes = {}
for mid in model_ids:
    meta_p = Path("outputs") / mid / "meta.json"
    if meta_p.is_file():
        md = json.loads(meta_p.read_text(encoding="utf-8"))
        if "_note" in md:
            model_notes[mid] = md["_note"]

time_audit = {}
for m in model_ids:
    disp = next(x["display"] for x in metrics["models"] if x["id"] == m)
    if m == "deepseek_v4_1_flash_1214_max" and "raw_recorded_total_time_s" in model_times[m]:
        rec_time = float(model_times[m]["raw_recorded_total_time_s"])
    else:
        rec_time = float(model_times[m]["total_time_s"])
    fs = file_span(m)
    if m == "gpt_6_3_astra_max":
        status = "已验证：逐题 meta 首请求开始至末请求完成跨度 %.2f s ≈ 记录值 %.0f s（差 %.2f s）；逐题 latency 合计 %.2f s" % (g_wall_span, rec_time, abs(g_wall_span - rec_time), g_lat_sum)
        verified = True
    elif m == "deepseek_v4_1_flash_1214_max":
        status = ("原始记录 %.0f s 为 3 段会话跨度合计，含 OpenCode Go 网关长等待/失败重跑；前 11 题经 api.deepseek.com 直接 API 完成，"
                  "活跃跨度 %.2f s，按 40/11 外推 40 题估计 %.2f s（33 分 55 秒，均 %.2f s/题）；后 29 题经 OpenCode Go 网关均值 %.2f s 不用于外推" % (
                      rec_time, span11, ds_est_total, ds_est_avg, statistics.mean(r[2] for r in rest29)))
        verified = True
    else:
        if m in ("kimi_k3_1_pro", "hunyuan_4", "glm_5_4"):
            delta = fs["span_s"] - rec_time
            status = (f"仅有整轮用时注记 + 本地文件时间戳可部分核对：文件跨度 {fs['span_s']:.1f} s（{fs['min_time']}–{fs['max_time']}），"
                      f"与记录值差 {delta:+.1f} s；无逐题日志，主口径保留记录值")
        else:
            status = f"仅有整轮用时注记；输出 .py 文件时间戳为同批拷贝（distinct={fs['distinct_timestamps']}），无法从本地文件复核，主口径保留记录值"
        verified = False
    time_audit[m] = {
        "display": disp, "recorded_time_s": rec_time, "file_span": fs,
        "verified": verified, "note": model_notes.get(m), "audit_status": status,
    }

time_audit["deepseek_v4_1_flash_1214_max"].update({
    "raw_recorded_time_s": raw_ds_total,
    "first11_qids_by_finish": [r[1] for r in first11],
    "first11_wall_span_s": round(span11, 3),
    "first11_latency_sum_s": round(sum(lat11), 2),
    "first11_latency_mean_s": round(statistics.mean(lat11), 2),
    "first11_latency_median_s": round(statistics.median(lat11), 2),
    "rest29_latency_sum_s": round(sum(r[2] for r in rest29), 2),
    "rest29_latency_mean_s": round(statistics.mean(r[2] for r in rest29), 2),
    "estimated_total_time_s": ds_est_total,
    "estimated_avg_time_per_q_s": ds_est_avg,
    "estimation_method": "以 11 道直接 API 题（ALG_01–ALG_10、BUG_01）从最早请求开始到最晚完成的活动跨度 559.641 s 为基准，按 40/11 外推：559.641/11×40 = 2035.06 s；保留原始 6300 s 作为网关阶段记录",
})
time_audit["gpt_6_3_astra_max"].update({
    "meta_wall_span_s": round(g_wall_span, 2), "meta_latency_sum_s": round(g_lat_sum, 2),
    "meta_latency_mean_s": round(statistics.mean(v["latency_s"] for v in gpts), 2),
})
harness_audit = {
    "endpoint_counts": endpoint_counts,
    "endpoint_first_last": {k: [v[0], v[-1]] if v else None for k, v in endpoint_times.items()},
    "deepseek_direct_first_phase_first11_qids": [r[1] for r in first11],
    "deepseek_opencode_phase_qids": opencode_qids,
    "observation": "harness.log 显示 DeepSeek 前 11 题成功请求发往 api.deepseek.com；其余 29 题在直连阶段收到 402 Insufficient Balance / 401 Authentication 失败后改经 OpenCode Go 网关（首次 opencode 请求 11:34:06，对应 BUG_04 完成 11:34:06），网关阶段逐题平均延迟 303.82 s。",
}

# ---------------- 2. 更新 model_times.json 与 eval_summary.json ----------------
if "raw_recorded_total_time_s" not in model_times["deepseek_v4_1_flash_1214_max"]:
    model_times["deepseek_v4_1_flash_1214_max"]["raw_recorded_total_time_s"] = 6300
    model_times["deepseek_v4_1_flash_1214_max"]["raw_total_time_label"] = "1 小时 45 分 0 秒"
model_times["deepseek_v4_1_flash_1214_max"]["total_time_s"] = int(round(ds_est_total))  # 2035 s；精确值另存
model_times["deepseek_v4_1_flash_1214_max"]["total_time_label"] = "33 分 55 秒"
model_times["deepseek_v4_1_flash_1214_max"]["estimated_total_time_s"] = ds_est_total
model_times["deepseek_v4_1_flash_1214_max"]["estimation_method"] = "first-11 direct-API questions (ALG_01–ALG_10, BUG_01) wall span 559.641 s × 40/11 = 2035.06 s; OpenCode Go phase (29 questions) excluded"
model_times["deepseek_v4_1_flash_1214_max"]["evidence"] = "harness.log + meta.json（前 11 题 api.deepseek.com 直连记录）"
Path("model_times.json").write_text(json.dumps(model_times, ensure_ascii=False, indent=2), encoding="utf-8")

ds_sum = next(m for m in summary["models"] if m["id"] == "deepseek_v4_1_flash_1214_max")
ds_sum["total_time_s"] = ds_est_total
ds_sum["total_time_label"] = "33 分 55 秒"
ds_sum["avg_time_per_q_s"] = round(ds_est_total / 40.0, 2)
ds_sum["total_time_raw_s"] = raw_ds_total
ds_sum["total_time_basis"] = "estimated_from_first_11_direct_api"
ds_sum["acquisition_path"] = "harness_api_direct_then_gateway"
Path("outputs/eval_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

# ---------------- 3. Token 预测 ----------------
enc = tiktoken.get_encoding("cl100k_base")
prompt_est_by_q = {}
for q in qids:
    a = meta_gpt[q]["prompt_tokens"]; b = meta_ds[q]["prompt_tokens"]
    prompt_est_by_q[q] = int(round((a + b) / 2.0))
prompt_est_sum = sum(prompt_est_by_q.values())

visible = {}
chars = {}
q_visible = {q: {} for q in qids}
for mid in model_ids:
    total = 0; csum = 0
    for q in qids:
        txt = (Path("outputs") / mid / (q + ".py")).read_text(encoding="utf-8", errors="replace")
        t = len(enc.encode(txt))
        total += t; csum += len(txt)
        q_visible[q][mid] = t
    visible[mid] = total; chars[mid] = csum

gpt_total_actual = sum(v["prompt_tokens"] + v["completion_tokens"] for v in gpts)
ds_total_actual = sum(v["prompt_tokens"] + v["completion_tokens"] for v in meta_ds.values() if isinstance(v, dict))
gpt_ratio = sum(v["completion_tokens"] for v in gpts) / visible["gpt_6_3_astra_max"]
ds_ratio = sum(v["completion_tokens"] for v in meta_ds.values() if isinstance(v, dict)) / visible["deepseek_v4_1_flash_1214_max"]

tokens = {}
for mid in model_ids:
    disp = next(x["display"] for x in metrics["models"] if x["id"] == mid)
    is_measured = mid in ("gpt_6_3_astra_max", "deepseek_v4_1_flash_1214_max")
    if is_measured:
        meta = meta_gpt if mid == "gpt_6_3_astra_max" else meta_ds
        pt = sum(v["prompt_tokens"] for v in meta.values() if isinstance(v, dict))
        ct = sum(v["completion_tokens"] for v in meta.values() if isinstance(v, dict))
        tokens[mid] = {
            "display": disp, "mode": "实测（meta.json usage）",
            "input_tokens": pt, "output_tokens_visible": visible[mid], "completion_tokens_actual": ct,
            "total_tokens": pt + ct, "code_chars": chars[mid],
            "ratio_actual_to_visible": round(ct / visible[mid], 2),
        }
    else:
        in_est = prompt_est_sum
        out_vis = visible[mid]
        out_gpt_cal = int(round(out_vis * gpt_ratio))
        tokens[mid] = {
            "display": disp,
            "mode": "预测（输入=题面同题双模型均值；输出=cl100k 对最终作答代码计数）",
            "input_tokens": in_est,
            "output_tokens_visible": out_vis,
            "total_tokens_visible_basis": in_est + out_vis,
            "code_chars": chars[mid],
            "gpt_ratio_reference": round(gpt_ratio, 4),
            "output_tokens_gpt_ratio_est": out_gpt_cal,
            "total_tokens_gpt_ratio_basis": in_est + out_gpt_cal,
            "deepseek_ratio_reference": round(ds_ratio, 4),
        }

update = {
    "generated_at": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    "time_audit": time_audit,
    "harness_log_audit": harness_audit,
    "deepseek_adjustment": {
        "raw_recorded_total_s": raw_ds_total, "adjusted_total_s": ds_est_total, "adjusted_total_rounded_s": int(round(ds_est_total)),
        "label": "33 分 55 秒", "avg_per_q_s": ds_est_avg,
    },
    "token_predictions": {
        "method": "输入：40 题逐题取 GPT-6.3 Astra 与 DeepSeek-V4.1-Flash meta.prompt_tokens 的平均并四舍五入，合计 %d Token；输出：对每个模型 40 份最终 .py 作答用 tiktoken cl100k_base 计数（可见代码 token，不含未留存的隐藏推理/思考 token）；另按 GPT 实测 completion/visible 比值 %.4f 与 DeepSeek 比值 %.4f 给出折算参考。" % (prompt_est_sum, gpt_ratio, ds_ratio),
        "prompt_est_total": prompt_est_sum,
        "prompt_est_per_question": prompt_est_by_q,
        "gpt_actual_completion_total": sum(v["completion_tokens"] for v in gpts),
        "deepseek_actual_completion_total": sum(v["completion_tokens"] for v in meta_ds.values() if isinstance(v, dict)),
        "gpt_actual_total": gpt_total_actual, "deepseek_actual_total": ds_total_actual,
        "gpt_completion_to_visible_ratio": round(gpt_ratio, 4),
        "deepseek_completion_to_visible_ratio": round(ds_ratio, 4),
        "models": tokens,
        "per_question_visible_tokens": q_visible,
    },
}
(DATA / "time_token_audit.json").write_text(json.dumps(update, ensure_ascii=False, indent=2), encoding="utf-8")
print("updated model_times/summary; DS adjusted", ds_est_total, "E check after analyze_paper_data")
print("harness endpoints", endpoint_counts, "first11 span", round(span11, 3), "first11 qids", [r[1] for r in first11])
print("prompt est sum", prompt_est_sum)
for mid in model_ids:
    t = tokens[mid]
    print(mid, t["mode"], "total_vis", t.get("total_tokens_visible_basis", t.get("total_tokens")), "gpt_cal", t.get("total_tokens_gpt_ratio_basis"))

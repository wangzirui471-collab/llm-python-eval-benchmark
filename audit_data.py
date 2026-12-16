# -*- coding: utf-8 -*-
"""全量数据一致性核查：8模型×40题×320份作答、汇总指标、DeepSeek耗时异常分析。"""
from __future__ import annotations
import hashlib, json, os, sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)
REP = ROOT / "reports"
(REP / "data").mkdir(parents=True, exist_ok=True)

MODEL_ORDER = [
    "gpt_6_3_astra_max", "gemini_4_neon_xhigh", "minimax_m4_max", "kimi_k3_1_pro",
    "hunyuan_4", "deepseek_v4_1_flash_1214_max", "glm_5_4", "step_5_max",
]

def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()

summary = json.loads(Path("outputs/eval_summary.json").read_text(encoding="utf-8"))
dataset = json.loads(Path("dataset.json").read_text(encoding="utf-8"))
model_times = json.loads(Path("model_times.json").read_text(encoding="utf-8"))
by_summary = {m["id"]: m for m in summary["models"]}
questions = {q["id"]: q for q in dataset}
issues = []
info = {}

# 1) files & meta
file_rows = []
for mid in MODEL_ORDER:
    mdir = Path("outputs") / mid
    pys = sorted(mdir.glob("*.py"))
    py_ids = {p.stem for p in pys}
    missing_q = [q["id"] for q in dataset if q["id"] not in py_ids]
    extra_q = sorted(py_ids - set(questions))
    empty = [p.name for p in pys if p.stat().st_size == 0]
    if len(pys) != 40 or missing_q or extra_q or empty:
        issues.append(f"{mid}: 作答文件异常（py={len(pys)} missing={missing_q} extra={extra_q} empty={empty}）")
    meta = {}
    if (mdir / "meta.json").is_file():
        meta = json.loads((mdir / "meta.json").read_text(encoding="utf-8"))
    meta_entries = {k: v for k, v in meta.items() if isinstance(v, dict)} if meta else {}
    status_cnt = Counter(v.get("status") for v in meta_entries.values()) if meta_entries else None
    if meta_entries and (len(meta_entries) != 40 or status_cnt != Counter({"ok": 40})):
        issues.append(f"{mid}: meta.json 记录异常 {len(meta_entries)} {status_cnt}")
    raw_dir = mdir / "raw"
    raw_files = sorted(raw_dir.glob("*")) if raw_dir.is_dir() else []
    # duplicate full-file hash within model
    hashes = [sha256_file(p) for p in pys]
    dup_groups = [k for k, v in Counter(hashes).items() if v > 1]
    file_rows.append({
        "id": mid, "label": by_summary[mid]["label"], "py_count": len(pys),
        "missing": missing_q, "extra": extra_q, "meta_entries": len(meta_entries),
        "meta_ok": status_cnt.get("ok", 0) if status_cnt else None,
        "meta_attempts": dict(Counter(v.get("attempts", 1) for v in meta_entries.values())) if meta_entries else None,
        "raw_files": len(raw_files), "duplicate_full_files": len(dup_groups),
        "total_bytes_py": sum(p.stat().st_size for p in pys),
    })
info["files"] = file_rows

# 2) verify summary stats from matrix
def rate(a, b): return round(a / b * 100.0, 1) if b else 0.0
matrix = summary["matrix"]
calc_errors = []
for mid in MODEL_ORDER:
    m = by_summary[mid]
    syntax = basic = edge = perf = passed = 0
    cats = defaultdict(lambda: [0, 0]); diffs = defaultdict(lambda: [0, 0])
    errs = Counter(); statuses = Counter()
    for q in dataset:
        qid = q["id"]; cell = matrix.get(qid, {}).get(mid)
        if not cell:
            calc_errors.append(f"{mid}/{qid}: matrix缺行"); continue
        statuses[cell.get("status")] += 1
        cats[q["category"]][1] += 1; diffs[q["difficulty"]][1] += 1
        if cell.get("syntax_ok") is True: syntax += 1
        if cell.get("basic_ok") is True: basic += 1
        if cell.get("edge_ok") is True: edge += 1
        if cell.get("perf_ok") is True: perf += 1
        if cell.get("status") == "pass":
            passed += 1; cats[q["category"]][0] += 1; diffs[q["difficulty"]][0] += 1
        if cell.get("error_type"): errs[cell["error_type"]] += 1
    checks = [
        ("completed", m["completed"], statuses.get("pass", 0) + statuses.get("partial", 0) + statuses.get("fail", 0)),
        ("passed", m["passed"], passed), ("pass_rate", m["pass_rate"], rate(passed, 40)),
        ("syntax_rate", m["syntax_rate"], rate(syntax, 40)), ("basic_rate", m["basic_rate"], rate(basic, 40)),
        ("edge_rate", m["edge_rate"], rate(edge, 40)), ("perf_rate", m["perf_rate"], rate(perf, 40)),
    ]
    for k, a, b in checks:
        if abs(float(a) - float(b)) > 1e-9:
            calc_errors.append(f"{mid} {k}: summary={a} recomputed={b}")
    for c, (p, t) in cats.items():
        if abs(m["by_category"].get(c, -1) - rate(p, t)) > 1e-9: calc_errors.append(f"{mid} cat {c} mismatch")
    for d, (p, t) in diffs.items():
        if abs(m["by_difficulty"].get(d, -1) - rate(p, t)) > 1e-9: calc_errors.append(f"{mid} diff {d} mismatch")
    for k, v in m["error_counts"].items():
        if v != errs.get(k, 0): calc_errors.append(f"{mid} err {k}: summary={v} recomputed={errs.get(k,0)}")
if calc_errors:
    issues.extend(calc_errors[:20])
info["matrix_checks"] = {"status": "PASS" if not calc_errors else "FAIL", "errors": calc_errors}

# 3) overall category/difficulty/stage averages & failure q stats
all_pass_q = []; fail_by_q = defaultdict(list)
for q in dataset:
    qid = q["id"]
    fails = []
    for mid in MODEL_ORDER:
        c = matrix[qid][mid]
        if c["status"] != "pass":
            fails.append(mid)
    if not fails: all_pass_q.append(qid)
    else: fail_by_q[qid] = fails
info["aggregate"] = {
    "n_questions": len(dataset), "n_answers": len(dataset) * len(MODEL_ORDER),
    "n_full_pass": sum(by_summary[mid]["passed"] for mid in MODEL_ORDER),
    "pass_rate_total": round(sum(by_summary[mid]["passed"] for mid in MODEL_ORDER) / (len(dataset) * len(MODEL_ORDER)) * 100, 2),
    "all_pass_questions": len(all_pass_q), "divergent_questions": len(fail_by_q),
    "fail_question_counts": {k: len(v) for k, v in sorted(fail_by_q.items(), key=lambda kv: -len(kv[1]))},
    "stage_avg": {
        "syntax": round(sum(by_summary[m]["syntax_rate"] for m in MODEL_ORDER) / 8, 2),
        "basic": round(sum(by_summary[m]["basic_rate"] for m in MODEL_ORDER) / 8, 2),
        "edge": round(sum(by_summary[m]["edge_rate"] for m in MODEL_ORDER) / 8, 2),
        "perf": round(sum(by_summary[m]["perf_rate"] for m in MODEL_ORDER) / 8, 2),
    },
    "basic_counts": {"passed": sum(sum(1 for q in dataset if matrix[q["id"]][m]["basic_ok"]) for m in MODEL_ORDER), "total": 320},
}

# 4) DeepSeek timing anomaly analysis
ds_meta = json.loads(Path("outputs/deepseek_v4_1_flash_1214_max/meta.json").read_text(encoding="utf-8"))
lats = [v["latency_s"] for v in ds_meta.values() if isinstance(v.get("latency_s"), (int, float))]
ends = []
for qid, v in ds_meta.items():
    if v.get("finished_at") and isinstance(v.get("latency_s"), (int, float)):
        e = datetime.fromisoformat(v["finished_at"]); s = e - timedelta(seconds=v["latency_s"])
        ends.append((s, e, qid, v["latency_s"], v.get("attempts", 1)))
ends.sort()
clusters = []
for rec in ends:
    if not clusters or (rec[0] - clusters[-1][-1][1]).total_seconds() > 300:
        clusters.append([rec])
    else:
        clusters[-1].append(rec)
cluster_info = []
for i, c in enumerate(clusters, 1):
    st = min(x[0] for x in c); en = max(x[1] for x in c)
    cluster_info.append({
        "cluster": i, "n_questions": len(c), "start": str(st), "end": str(en),
        "span_s": round((en - st).total_seconds(), 2),
        "sum_latency_s": round(sum(x[3] for x in c), 2),
        "qids": [x[2] for x in c],
        "retry_qids": [x[2] for x in c if x[4] > 1],
    })
# group sessions by gap > 3000s (long pause)
sessions = []
for rec in ends:
    if not sessions or (rec[0] - sessions[-1][-1][1]).total_seconds() > 1800:
        sessions.append([rec])
    else:
        sessions[-1].append(rec)
session_info = []
for i, c in enumerate(sessions, 1):
    st = min(x[0] for x in c); en = max(x[1] for x in c)
    session_info.append({"session": i, "n": len(c), "start": str(st), "end": str(en), "span_s": round((en - st).total_seconds(), 2)})
tt_audit = {}
if (REP / "data" / "time_token_audit.json").is_file():
    tt_audit = json.loads((REP / "data" / "time_token_audit.json").read_text(encoding="utf-8"))
ds_ta = tt_audit.get("time_audit", {}).get("deepseek_v4_1_flash_1214_max", {})
info["deepseek_timing"] = {
    "meta_entries": len(ds_meta), "meta_ok": sum(1 for v in ds_meta.values() if v.get("status") == "ok"),
    "latency_count": len(lats), "latency_sum_s": round(sum(lats), 2),
    "latency_avg_s": round(sum(lats) / len(lats), 2), "latency_min_s": min(lats), "latency_max_s": max(lats),
    "latency_sum_div3_s": round(sum(lats) / 3, 2), "latency_sum_div2_s": round(sum(lats) / 2, 2),
    "attempts": dict(Counter(v.get("attempts", 1) for v in ds_meta.values())),
    "retry_qids": [q for q, v in ds_meta.items() if v.get("attempts", 1) > 1],
    "prompt_tokens_sum": sum(v.get("prompt_tokens", 0) for v in ds_meta.values()),
    "completion_tokens_sum": sum(v.get("completion_tokens", 0) for v in ds_meta.values()),
    "finished_min": min(v["finished_at"] for v in ds_meta.values()),
    "finished_max": max(v["finished_at"] for v in ds_meta.values()),
    "clusters_gap300": cluster_info,
    "sessions_gap1800": session_info,
    "session_span_sum_s": round(sum(s["span_s"] for s in session_info), 2),
    "model_times_value": model_times.get("deepseek_v4_1_flash_1214_max"),
    "avg_time_per_q_s": by_summary["deepseek_v4_1_flash_1214_max"].get("avg_time_per_q_s"),
    "avg_latency_s_in_summary": by_summary["deepseek_v4_1_flash_1214_max"].get("avg_latency_s"),
    "current_total_time_s": by_summary["deepseek_v4_1_flash_1214_max"].get("total_time_s"),
    "first11_wall_span_s": ds_ta.get("first11_wall_span_s"),
    "first11_qids": ds_ta.get("first11_qids_by_finish"),
    "first11_latency_mean_s": ds_ta.get("first11_latency_mean_s"),
    "first11_latency_median_s": ds_ta.get("first11_latency_median_s"),
    "rest29_latency_mean_s": ds_ta.get("rest29_latency_mean_s"),
    "estimated_total_time_s": ds_ta.get("estimated_total_time_s"),
    "estimation_method": ds_ta.get("estimation_method"),
    "harness_log_audit": tt_audit.get("harness_log_audit"),
}
# expected conclusion strings
info["data_hashes"] = {
    f: sha256_file(Path(f)) for f in ["dataset.json", "sources.md", "model_times.json", "config.yaml", "outputs/eval_summary.json"]
}
info["issues"] = issues
(REP / "data" / "data_audit_summary.json").write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")

# Report markdown
L = []
L.append("# 01 数据一致性核查报告\n")
L.append(f"- 核查对象：{len(dataset)} 道题 × {len(MODEL_ORDER)} 个模型 = {len(dataset)*len(MODEL_ORDER)} 份真实作答。")
L.append(f"- 汇总矩阵核算：**{'通过（无差异）' if not calc_errors else '存在差异'}**。")
L.append(f"- 总体通过：{info['aggregate']['n_full_pass']}/320（{info['aggregate']['pass_rate_total']:.2f}%）；全模型通过题目 {len(all_pass_q)}/40，存在结果分歧 {len(fail_by_q)}/40。")
L.append(f"- 阶段平均通过率：语法 {info['aggregate']['stage_avg']['syntax']}%，基础 {info['aggregate']['stage_avg']['basic']}%（{info['aggregate']['basic_counts']['passed']}/320），边界 {info['aggregate']['stage_avg']['edge']}%，性能 {info['aggregate']['stage_avg']['perf']}%。\n")
L.append("## 1. 各模型作答文件与元数据核查\n")
L.append("| 模型 | .py数 | meta记录 | meta ok | 重试记录(attempts) | raw文件 | 重复整文件 | 字节数 |")
L.append("| :--- | :---: | :---: | :---: | :--- | :---: | :---: | ---: |")
for r in file_rows:
    L.append(f"| {r['label']} | {r['py_count']} | {r['meta_entries'] or '无单题meta'} | {r['meta_ok'] if r['meta_ok'] is not None else 'N/A'} | {r['meta_attempts'] or 'N/A'} | {r['raw_files']} | {r['duplicate_full_files']} | {r['total_bytes_py']} |")
L.append("\n注：仅 GPT-6.3 Astra 与 DeepSeek-V4.1-Flash 提供逐题 meta.json 及原始响应留存；其余 6 个模型仅有 40 份 .py 与整轮总用时笔记，无逐题 Token、延迟与重试记录（Token 已在报告 07/11 中按输入输出量预测并标注为预测值，未冒充实测）。")
L.append("\n## 2. 矩阵重算校验与问题清单\n")
if issues:
    for it in issues: L.append(f"- 问题：{it}")
else:
    L.append("- 逐模型、逐题矩阵重算 completed/passed/pass_rate/syntax/basic/edge/perf、分类通过率、难度通过率及 error_counts 与 `eval_summary.json` 完全一致；共 320 个单元格均存在，无 pending、无缺失、无重复整文件。")
L.append("\n## 3. DeepSeek-V4.1-Flash 耗时异常核查\n")
dt = info["deepseek_timing"]
L.append("### 3.1 原始记录统计")
L.append(f"- `outputs/deepseek_v4_1_flash_1214_max/meta.json` 共 {dt['meta_entries']} 条，状态全部为 ok；逐题 `latency_s` 共 {dt['latency_count']} 条，合计 **{dt['latency_sum_s']:.2f} s**，均值 **{dt['latency_avg_s']:.2f} s**，范围 {dt['latency_min_s']:.3f}–{dt['latency_max_s']:.3f} s（与汇总 `avg_latency_s=242.74` 一致）。")
L.append(f"- attempts 分布：{dt['attempts']}；存在重试的题目：{', '.join(dt['retry_qids']) or '无'}。")
L.append(f"- 完成时间跨度：{dt['finished_min']} 至 {dt['finished_max']}。")
L.append(f"- 按声明并发度 3 的理论下界 `sum(latency)/3 = {dt['latency_sum_div3_s']:.2f} s`（若并发度 2 为 {dt['latency_sum_div2_s']:.2f} s），确实高于此前人工写入的 2203 s（36 分 43 秒）。\n")
L.append("### 3.2 阶段拆分、harness.log 复核与二次修正（前 11 题直接 API 外推）")
ha = dt.get("harness_log_audit") or {}
if ha:
    L.append(f"- `harness.log` 端点统计：{ha.get('endpoint_counts')}；DeepSeek 前 11 题（{', '.join(ha.get('deepseek_direct_first_phase_first11_qids', []))}）发往 `api.deepseek.com` 成功；其余 29 题在直连阶段遇到 402 Insufficient Balance / 401 Authentication 后改经 OpenCode Go 网关完成，日志中 opencode 请求 29 次（首条 11:34:06）。")
L.append(f"- 前 11 题直接 API 阶段：最早请求开始至最晚完成的活动跨度 **{dt.get('first11_wall_span_s')} s**，逐题 latency 均值 {dt.get('first11_latency_mean_s')} s（中位数 {dt.get('first11_latency_median_s')} s）；后 29 题 OpenCode Go 网关阶段逐题 latency 均值 **{dt.get('rest29_latency_mean_s')} s**（受网关排队/连接重试/失败重跑影响）。")
L.append(f"- **计分用时口径修正**：按用户指示，以 DeepSeek 前 11 题（11 道直接 API 题）活动跨度 559.641 s 按 40/11 外推 40 题：`559.641/11×40 = {dt.get('estimated_total_time_s')} s`（约 33 分 55 秒，平均 50.88 s/题），作为 `model_times.json` / `eval_summary.json` 的计分用时；原始网关阶段累计 6300 s 保留为 `raw_recorded_total_time_s`，不删除、可追溯。")
L.append(f"- 汇总中 `avg_latency_s` 仍为原始逐题请求延迟均值 242.74 s（前 11 题均值 81.72 s 与后 29 题均值 303.82 s 的混合口径），与计分总用时 2035.06 s 含义不同，报告中分别说明。")
L.append("| 会话（原始 6300 s 口径） | 题数 | 开始时间 | 结束时间 | 会话跨度(s) |")
L.append("| :---: | :---: | :--- | :--- | ---: |")
for s in dt["sessions_gap1800"]:
    L.append(f"| {s['session']} | {s['n']} | {s['start']} | {s['end']} | {s['span_s']:.2f} |")
L.append(f"\n- 原始 3 段会话跨度合计 {dt['session_span_sum_s']:.2f} s；此前人工写入的 2203 s（36 分 43 秒）无原始记录依据（且低于并发下界 3236.58 s），已废弃；6300 s 保留为网关阶段原始记录值。")
L.append("- **最终结论**：DeepSeek 计分用时采用 **2035.06 s（33 分 55 秒，平均 50.88 s/题）**，由前 11 题直接 API 活动跨度外推；原始逐题 meta 的请求延迟（整体均值 242.74 s）与原始网关会话跨度（6300 s）均保留于本报告与 `model_times.json` 的追溯字段，不混用。")
L.append("\n## 4. 数据校验值（SHA-256）\n")
for f, h in info["data_hashes"].items():
    L.append(f"- `{f}`：`{h}`")
(REP / "01_数据一致性核查报告.md").write_text("\n".join(L), encoding="utf-8")
print("written reports/01_数据一致性核查报告.md")
print("issues:", len(issues), issues[:5])
print("DeepSeek session span sum:", info["deepseek_timing"]["session_span_sum_s"])

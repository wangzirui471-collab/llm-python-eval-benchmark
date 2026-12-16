# -*- coding: utf-8 -*-
"""模型身份、配置与实际采集路径审计，生成 reports/02_模型身份与采集路径审计报告.md 与 JSON。"""
from __future__ import annotations
import json, os, re, sys
from collections import Counter
from datetime import datetime
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)
REP = ROOT / "reports"
DATA = REP / "data"
DATA.mkdir(parents=True, exist_ok=True)

cfg = yaml.safe_load(Path("config.yaml").read_text(encoding="utf-8"))
summary = json.loads(Path("outputs/eval_summary.json").read_text(encoding="utf-8"))
metrics = json.loads(Path("paper_figures/paper_metrics.json").read_text(encoding="utf-8"))
times = json.loads(Path("model_times.json").read_text(encoding="utf-8"))
cfg_models = {m["name"]: m for m in cfg.get("models", [])}
acq = cfg.get("acquisition_status", {})

ORDER = [
    ("gpt_6_3_astra_max", "GPT-6.3 Astra"),
    ("deepseek_v4_1_flash_1214_max", "DeepSeek-V4.1-Flash"),
    ("gemini_4_neon_xhigh", "Gemini 4 Neon"),
    ("minimax_m4_max", "MiniMax-M4"),
    ("kimi_k3_1_pro", "Kimi K3.1 Pro"),
    ("hunyuan_4", "Hunyuan 4"),
    ("glm_5_4", "GLM-5.4"),
    ("step_5_max", "Step-5"),
]
SUMM = {m["id"]: m for m in summary["models"]}
MET = {m["id"]: m for m in metrics["models"]}

# harness.log 审计
log_text = Path("harness.log").read_text(encoding="utf-8", errors="replace") if Path("harness.log").is_file() else ""
log_lines = log_text.splitlines()
log_ts = re.findall(r"^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})", log_text, flags=re.M)
log_urls = Counter(re.findall(r"https?://[A-Za-z0-9._:\\/-]+", log_text))
# 只保留 http(s) 前缀 URL 中 host/path 的干净形式
clean_urls = Counter()
for u in re.findall(r"https?://[^\s\"']+", log_text):
    clean_urls[u.rstrip('".,)】')] += 1
model_mentions = {}
for mid, disp in ORDER:
    pats = [mid, disp, "deepseek", "gpt"] if mid.startswith("deepseek") else ([mid, disp, "gpt"] if mid.startswith("gpt") else [mid, disp])
    model_mentions[mid] = sum(len(re.findall(p, log_text, flags=re.I)) for p in pats)
log_summary = {
    "lines": len(log_lines), "first_ts": log_ts[0] if log_ts else None, "last_ts": log_ts[-1] if log_ts else None,
    "urls": dict(clean_urls.most_common(8)), "model_mentions": model_mentions,
    "http_200_count": len(re.findall(r"HTTP/1\.1 200 OK", log_text)),
}

records = {}
for mid, disp in ORDER:
    mdir = Path("outputs") / mid
    pys = sorted(mdir.glob("*.py"))
    meta_note = None
    meta_entries = 0
    meta_ok = 0
    meta_keys = []
    raw_files = 0
    latencies = []
    pt = ct = 0
    finished = []
    if (mdir / "meta.json").is_file():
        meta = json.loads((mdir / "meta.json").read_text(encoding="utf-8"))
        meta_entries = sum(1 for v in meta.values() if isinstance(v, dict))
        meta_ok = sum(1 for v in meta.values() if isinstance(v, dict) and v.get("status") == "ok")
        if meta_entries == 0:
            meta_note = meta.get("_note")
        else:
            real = [v for v in meta.values() if isinstance(v, dict)]
            meta_keys = sorted(set(k for v in real for k in v.keys()))
            latencies = [v["latency_s"] for v in real if isinstance(v.get("latency_s"), (int, float))]
            pt = sum(v["prompt_tokens"] for v in real if isinstance(v.get("prompt_tokens"), int))
            ct = sum(v["completion_tokens"] for v in real if isinstance(v.get("completion_tokens"), int))
            finished = [v["finished_at"] for v in real if v.get("finished_at")]
            attempts = Counter(v.get("attempts", 1) for v in real)
            meta_note = f"逐题 meta {meta_entries} 条（ok {meta_ok}）；attempts={dict(attempts)}"
    raw_dir = mdir / "raw"
    raw_files = len(list(raw_dir.glob("*"))) if raw_dir.is_dir() else 0
    mt = times.get(mid, {})
    rec = {
        "id": mid, "display": disp,
        "config_present": mid in cfg_models,
        "config_model_ref": cfg_models.get(mid, {}).get("model") if mid in cfg_models else None,
        "config_type": cfg_models.get(mid, {}).get("type") if mid in cfg_models else None,
        "config_effort": cfg_models.get(mid, {}).get("reasoning_effort") if mid in cfg_models else None,
        "access_mode": acq.get(mid, {}).get("access_mode"),
        "acquisition_path": acq.get(mid, {}).get("acquisition_path"),
        "acq_evidence": acq.get(mid, {}).get("evidence"),
        "summary_acquisition_path": SUMM[mid].get("acquisition_path"),
        "summary_evidence_level": SUMM[mid].get("acquisition_evidence_level"),
        "py_files": len(pys),
        "meta_entries": meta_entries, "meta_ok": meta_ok, "meta_note": meta_note,
        "raw_files": raw_files,
        "per_question_meta": meta_entries > 0, "raw_responses": raw_files > 0,
        "latency_avg_s": round(sum(latencies) / len(latencies), 2) if latencies else None,
        "latency_sum_s": round(sum(latencies), 2) if latencies else None,
        "latency_median_s": round(sorted(latencies)[len(latencies)//2], 2) if latencies else None,
        "prompt_tokens_sum": pt if pt else None, "completion_tokens_sum": ct if ct else None,
        "finished_min": min(finished) if finished else None, "finished_max": max(finished) if finished else None,
        "total_time_s": mt.get("total_time_s"), "total_time_label": mt.get("total_time_label"),
        "avg_time_per_q_s": SUMM[mid].get("avg_time_per_q_s"),
        "pass_rate": SUMM[mid]["pass_rate"], "passed": SUMM[mid]["passed"],
        "composite": MET[mid]["composite"],
        "harness_log_mentions": model_mentions.get(mid),
        "evidence_status": "完整原始证据（逐题meta+raw+日志）" if (meta_entries == 40 and raw_files > 0 and model_mentions.get(mid, 0) > 0)
                           else ("仅答案文件+整轮用时注记（无逐题日志/Token/raw）" if len(pys) == 40 and meta_note else "证据不足"),
    }
    records[mid] = rec

out = {"config_models_listed": list(cfg_models.keys()), "harness_log": log_summary, "models": records}
(DATA / "identity_audit.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")

L = []
L.append("# 02 模型身份、配置与实际采集路径审计报告\n")
L.append("> 状态标注：**已完成并验证（静态审计）**；模型官方版本映射中无法由本仓库独立核验的部分标注为**缺少原始证据/无法独立验证**。本报告不调用付费 API、不猜测未记录参数。\n")
L.append("## 1 审计结论摘要\n")
verified = [records[m]["display"] for m, _ in ORDER if records[m]["evidence_status"].startswith("完整原始证据")]
L.append(f"- **实际由本文脚手架采集并留存逐题原始证据的模型仅 {len(verified)} 个（{ '、'.join(verified) }）**，共 80 份作答（40+40）；其余 6 个模型（240 份作答）仅有 `outputs/<模型>/<题号>.py` 与一条整轮用时 `_note`，无逐题 `meta.json`、Token、延迟、原始响应与调用日志。")
L.append(f"- `config.yaml` 列出 {len(cfg_models)} 个模型条目（{'、'.join(cfg_models.keys())}），其中仅 GPT-6.3 Astra 与 DeepSeek-V4.1-Flash 两条与本批实际脚手架采集证据对应；MiniMax-M4 与 Gemini 4 Neon 条目为预置模板而非本批实际配置（MiniMax-M4 为 API 调用［采集渠道记录为 WorkBuddy 客户端］，Gemini 4 Neon 为本地 CLI 调用；两者均无逐题日志）。")
L.append("- `harness.log` 仅出现 GPT 与 DeepSeek 两类请求记录；DeepSeek-V4.1-Flash 为**两阶段采集**：前 11 题（ALG_01–ALG_10、BUG_01）成功发往 `https://api.deepseek.com/v1/chat/completions`（官方直连）；其余 29 题在直连收到 402 Insufficient Balance / 401 Authentication 后，改经 OpenCode Go 网关（`POST https://opencode.ai/inference/go/openai/v1/chat/completions`，日志 29 次）完成。配置记录模型名为 `deepseek-v4.1-flash`（canonical 注释为 `deepseek/deepseek-v4.1-flash-1214`，网关映射未经服务方独立核验）。")
L.append("- 因此，原论文与 README/网站中“全部模型均由本文脚手架统一调度/全部在隔离沙箱中完成”的表述与原始记录不符，已全部改为如实说明：**调用方式上，除 Gemini 4 Neon 为本地 CLI 外，其余 7 个模型均通过 API 调用；数据留存上，仅 GPT-6.3 Astra 与 DeepSeek-V4.1-Flash 由本文脚手架采集并留存逐题 meta/raw，其余 5 个 API 模型（采集渠道记录为 WorkBuddy 客户端）与 Gemini 仅有作答与整轮用时注记（无逐题原始日志）**；同时将“隔离沙箱”统一更正为“独立临时目录子进程隔离判分”。")
L.append("- 其余 6 个模型未能留存统一系统提示词是否注入、采样参数（temperature/top_p/推理档位）、客户端版本与官方模型 ID 映射的原始证据，故跨模型比较应理解为“题面文本一致的快照对比”，而非严格接口级控制变量实验；该限制已写入论文有效性威胁与局限性。\n")

L.append("## 2 逐模型身份与采集证据表\n")
L.append("| 模型简称 | 目录 ID | config 模型标识/类型 | 记录推理档位 | 实际采集路径 | .py | 逐题 meta | raw 文件 | 逐题延迟/Tokens | 整轮用时 | 证据完整度 |")
L.append("| :--- | :--- | :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :--- |")
for mid, disp in ORDER:
    r = records[mid]
    cfg_str = f"{r['config_model_ref']} / {r['config_type']}" if r["config_present"] else "未配置端点（API 调用，仅整轮用时注记）"
    eff = r["config_effort"] or "未留存"
    if mid == "gpt_6_3_astra_max": eff = "xhigh"
    if mid == "deepseek_v4_1_flash_1214_max": eff = "max"
    if mid == "gemini_4_neon_xhigh": eff = "命令行默认高推理档（未独立核验）"
    if mid in ("minimax_m4_max", "kimi_k3_1_pro", "hunyuan_4", "glm_5_4", "step_5_max"): eff = "注记称极致/深度思考（未独立核验）"
    lat_tok = f"平均 {r['latency_avg_s']} s；in {r['prompt_tokens_sum']} / out {r['completion_tokens_sum']}" if r["latency_avg_s"] is not None else "未记录（N/A）"
    L.append(f"| {disp} | `{mid}` | {cfg_str} | {eff} | {r['acquisition_path']} | {r['py_files']}/40 | {r['meta_entries'] if r['meta_entries'] else '无（仅 _note）'} | {r['raw_files']} | {lat_tok} | {r['total_time_label']} | {r['evidence_status']} |")

L.append("\n### 2.1 各模型 meta 原始注记摘录\n")
for mid, disp in ORDER:
    r = records[mid]
    if r["meta_note"]:
        L.append(f"- **{disp}**：{r['meta_note']}")

L.append("\n## 3 harness.log 审计\n")
L.append(f"- 文件共 {log_summary['lines']} 行，时间范围 {log_summary['first_ts']} 至 {log_summary['last_ts']}；记录到 `HTTP/1.1 200 OK` {log_summary['http_200_count']} 次。")
L.append("- 出现的 URL 计数：" + "；".join(f"`{u}` × {c}" for u, c in log_summary["urls"].items()) + "。")
L.append("- 日志中模型相关提及次数：" + "，".join(f"{records[mid]['display']}={model_mentions.get(mid)}" for mid, _ in ORDER) + "（其余 6 模型为 0，进一步印证其非经本脚手架采集）。")
L.append("- 日志明确记录 DeepSeek 两阶段：10:38–10:47 前 11 题直连 `api.deepseek.com` 成功；10:42 与 11:19 其余题的直连请求返回 402/401；11:34:06 起 29 次 `opencode.ai` 网关请求成功完成剩余 29 题，期间存在 `APIConnectionError` 重试与长等待（后 29 题平均延迟 303.82 s）。该发现同时解释了 40 题为何分为多段会话及原始 3 段会话跨度 6300 s 的来源；详见报告 01、07、11。\n")

L.append("## 4 配置与实际采集差异清单及整改\n")
L.append("| 编号 | 原表述/配置问题 | 审计证据 | 风险等级 | 整改措施与状态 |")
L.append("| :---: | :--- | :--- | :---: | :--- |")
L.append("| 1 | 论文/README/网站称“全部模型均由本文脚手架统一调度” | 仅 GPT 与 DeepSeek 有脚手架逐题 meta+raw 与 harness.log 请求记录；其余 6 个模型 meta 仅为 `_note` | 高 | **已修改 config.yaml、论文、README、网站表述**（见整改总结报告 08 与验收） |")
L.append("| 2 | “隔离沙箱/安全沙箱”表述 | 判分器仅为临时目录 + `python -I` 子进程 + 超时，未实现容器/网络/文件隔离，且本机无 Docker | 高 | **已修改论文/README/网站为“独立临时目录子进程隔离判分”，并在局限性说明安全边界**；真正沙箱列为后续工作 |")
L.append("| 3 | DeepSeek 采集路径先前只写 OpenCode Go 网关，遗漏前 11 题官方直连阶段 | `harness.log` 端点计数：api.deepseek.com 69 次（含前 11 题成功与后续 402/401），opencode.ai 29 次成功（11:34:06 起）；前 11 题 meta 均值延迟 81.72 s，后 29 题 303.82 s | 高 | **已更新 config.yaml、报告 01/02/11 与论文 3.1/3.3/4.5**：前 11 题直连官方 API、其余 29 题经 OpenCode Go 网关；计分用时按前 11 题活跃跨度外推 2035.06 s，原始 6300 s 保留追溯 |")
L.append("| 4 | config.yaml 仅 4 个模型，覆盖不全且 MiniMax/Gemini 条目非本批实际路径 | outputs 共 8 个模型目录；MiniMax/Gemini meta 非脚手架记录 | 中 | **已重写 config.yaml 头部与条目注释并新增 `acquisition_status` 溯源登记**，未给缺失 5 模型编造 API 配置 |")
L.append("| 5 | 其余 6 模型缺少系统提示词/参数/官方 ID 原始证据 | 仅有 40 份 .py 与“整轮用时”注记 | 中 | **论文有效性威胁章节明确声明无法独立核验，结论限定为快照题面对比**；后续付费重跑方案见报告 08 |")
L.append("| 6 | 模型官方命名/版本映射部分无法联网独立核验 | 公开检索仅对部分名称有稳定页面，其余无稳定官方页面（沿用前期核验记录） | 中 | 论文仅将 GPT/DeepSeek 的配置标识写入 2.1 节，其余标注为“采集目录名/记录简称，未留存官方版本映射证据” |")

L.append("\n## 5 逐模型证据与论文口径映射（结论）\n")
L.append("- **调用方式与数据留存区分**：除 Gemini 4 Neon 为本地 CLI 外，其余 7 个模型均通过 API 调用；其中只有 GPT-6.3 Astra 与 DeepSeek-V4.1-Flash 留存逐题 meta/raw 并可复核配置级证据（GPT 为 OpenAI 兼容端点 `gpt-6.3-astra`/`reasoning_effort=xhigh`；DeepSeek 前 11 题直连 `api.deepseek.com`、后 29 题经 OpenCode Go 网关，模型标识 `deepseek-v4.1-flash`、`reasoning_effort=max`、stream，网关映射未获服务方独立核验）。")
L.append("- **仅有作答与整轮用时注记的模型**：MiniMax-M4、Kimi K3.1 Pro、Hunyuan 4、GLM-5.4、Step-5 属 API 调用（采集渠道记录为 WorkBuddy 客户端），Gemini 4 Neon 属本地 CLI 调用；均不得在论文中给出未经留存的端点、温度或官方版本细节。")
L.append("- **公开可复现边界**：本仓库可复现的是 40 题题库、参考解、判分器与对 320 份已有作答的离线重判；完整重跑 8 模型需用户提供各官方 API 配置与预算（费用估算见报告 07）。")
(REP / "02_模型身份与采集路径审计报告.md").write_text("\n".join(L), encoding="utf-8")
print("written reports/02; config listed", list(cfg_models.keys()))

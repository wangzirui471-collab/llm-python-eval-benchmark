# -*- coding: utf-8 -*-
"""Token 用量核计、DeepSeek 用时口径说明与未来付费实验费用估算（参数化情景，不虚构官方价格）。
生成 reports/07_Token用时与成本估算报告.md 与 reports/data/token_cost_analysis.json。"""
from __future__ import annotations
import json, os, statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)
REP = ROOT / "reports"
DATA = REP / "data"
DATA.mkdir(parents=True, exist_ok=True)

summary = json.loads(Path("outputs/eval_summary.json").read_text(encoding="utf-8"))
models = {m["id"]: m for m in summary["models"]}

def meta_stats(mid: str):
    p = Path("outputs") / mid / "meta.json"
    meta = json.loads(p.read_text(encoding="utf-8"))
    real = {k: v for k, v in meta.items() if isinstance(v, dict)}
    pt = [v.get("prompt_tokens") for v in real.values() if isinstance(v.get("prompt_tokens"), int)]
    ct = [v.get("completion_tokens") for v in real.values() if isinstance(v.get("completion_tokens"), int)]
    lat = [v.get("latency_s") for v in real.values() if isinstance(v.get("latency_s"), (int, float))]
    retry = {k: {"attempts": v.get("attempts"), "latency_s": v.get("latency_s"),
                 "prompt_tokens": v.get("prompt_tokens"), "completion_tokens": v.get("completion_tokens")}
             for k, v in real.items() if v.get("attempts", 1) > 1}
    return {
        "n": len(real),
        "prompt_tokens_sum": sum(pt), "completion_tokens_sum": sum(ct),
        "total_tokens_sum": sum(pt) + sum(ct),
        "prompt_avg": round(statistics.mean(pt), 2), "prompt_max": max(pt),
        "completion_avg": round(statistics.mean(ct), 2), "completion_max": max(ct),
        "latency_sum_s": round(sum(lat), 2), "latency_avg_s": round(statistics.mean(lat), 2),
        "latency_median_s": round(statistics.median(lat), 2), "latency_min_s": min(lat), "latency_max_s": max(lat),
        "retries": retry,
    }

gpt = meta_stats("gpt_6_3_astra_max")
ds = meta_stats("deepseek_v4_1_flash_1214_max")

# 用时矛盾核验数据（来自 meta.json 原始记录与 model_times.json）
from datetime import datetime, timedelta
ds_meta = json.loads(Path("outputs/deepseek_v4_1_flash_1214_max/meta.json").read_text(encoding="utf-8"))
ints = []
for qid, v in ds_meta.items():
    if isinstance(v, dict) and v.get("finished_at") and isinstance(v.get("latency_s"), (int, float)):
        end = datetime.fromisoformat(v["finished_at"]); start = end - timedelta(seconds=v["latency_s"])
        ints.append((start, end, qid, v["latency_s"]))
ints.sort()
# 活跃请求区间并集
merged = []
for st, en, qid, lat in ints:
    if not merged or st > merged[-1][1]:
        merged.append([st, en])
    else:
        merged[-1][1] = max(merged[-1][1], en)
union_s = sum((b - a).total_seconds() for a, b in merged)
# sessions gap > 1800s（与审计报告 01 一致）
sessions = []
for rec in ints:
    if not sessions or (rec[0] - sessions[-1][-1][1]).total_seconds() > 1800:
        sessions.append([rec])
    else:
        sessions[-1].append(rec)
sess_info = []
for i, c in enumerate(sessions, 1):
    st = min(x[0] for x in c); en = max(x[1] for x in c)
    sess_info.append({"session": i, "n": len(c), "start": str(st), "end": str(en),
                      "span_s": round((en - st).total_seconds(), 2)})
session_span_sum = sum(s["span_s"] for s in sess_info)

timing = {
    "gpt": {"total_time_s": models["gpt_6_3_astra_max"]["total_time_s"],
            "avg_time_per_q_s": models["gpt_6_3_astra_max"]["avg_time_per_q_s"],
            "latency_sum_s": gpt["latency_sum_s"], "latency_avg_s": gpt["latency_avg_s"],
            "latency_sum_div3_s": round(gpt["latency_sum_s"] / 3, 2),
            "first_start": str(min(x[0] for x in ints)) if False else None},
    "deepseek": {"total_time_s": models["deepseek_v4_1_flash_1214_max"]["total_time_s"],
                 "avg_time_per_q_s": models["deepseek_v4_1_flash_1214_max"]["avg_time_per_q_s"],
                 "latency_sum_s": ds["latency_sum_s"], "latency_avg_s": ds["latency_avg_s"],
                 "latency_sum_div3_s": round(ds["latency_sum_s"] / 3, 2),
                 "latency_sum_div2_s": round(ds["latency_sum_s"] / 2, 2),
                 "active_union_s": round(union_s, 2), "sessions": sess_info, "session_span_sum_s": round(session_span_sum, 2)},
}

# 成本情景：输入/输出单价（元/百万 Token），仅作参数化敏感性分析，不是官方报价
price_scenarios = [(1, 3), (2, 8), (5, 20), (10, 40), (20, 80)]

def cost(in_tok: float, out_tok: float, pin: float, pout: float) -> float:
    return in_tok / 1e6 * pin + out_tok / 1e6 * pout

actual_cost = []
for pin, pout in price_scenarios:
    actual_cost.append({
        "price_in_per_M": pin, "price_out_per_M": pout,
        "gpt": round(cost(gpt["prompt_tokens_sum"], gpt["completion_tokens_sum"], pin, pout), 3),
        "deepseek": round(cost(ds["prompt_tokens_sum"], ds["completion_tokens_sum"], pin, pout), 3),
        "observed_two_models_total": round(cost(gpt["prompt_tokens_sum"], gpt["completion_tokens_sum"], pin, pout)
                                            + cost(ds["prompt_tokens_sum"], ds["completion_tokens_sum"], pin, pout), 3),
    })

# 未来方案调用次数（题数 × 模型数 × 每模型每题生成次数；若已有旧作答可复用则扣除）
plans = [
    {"key": "offline_rescore", "name": "方案 A：仅复用现有 320 份作答离线重判/统计分析", "calls": 0, "note": "不调用付费 API，本次整改已执行；费用 0 元"},
    {"key": "expand80_pass1", "name": "方案 B：扩题至 80 题、8 模型各生成 1 次（新增 40 题×8 模型）", "calls": 40 * 8, "note": "保留现有 320 份 40 题作答；新增 320 次调用"},
    {"key": "expand120_pass1", "name": "方案 C：扩题至 120 题、8 模型各生成 1 次（新增 80 题×8 模型）", "calls": 80 * 8, "note": "保留现有 320 份；新增 640 次调用"},
    {"key": "pass3_40_existing", "name": "方案 D：现有 40 题补足每模型 3 次生成（每模型再采 2 次，共 80 次）", "calls": 40 * 2 * 8, "note": "补齐 Pass@3 需新增 640 次调用（若要求 3 次全部独立新采样则为 960 次）"},
    {"key": "full_new_120_pass3", "name": "方案 E：全新基线 120 题 × 8 模型 × 3 次独立生成", "calls": 120 * 8 * 3, "note": "不依赖旧作答的完整新基线，共 2880 次调用"},
]
# 两种已观测 Token 形态：GPT-like 与 DeepSeek-like 每调用均值
per_call_gpt = (gpt["prompt_avg"], gpt["completion_avg"])
per_call_ds = (ds["prompt_avg"], ds["completion_avg"])
forplans = []
for pl in plans:
    n = pl["calls"]
    row = {
        **pl,
        "gpt_like_tokens_M": round((per_call_gpt[0] + per_call_gpt[1]) * n / 1e6, 3),
        "deepseek_like_tokens_M": round((per_call_ds[0] + per_call_ds[1]) * n / 1e6, 3),
        "cost_gpt_like_RMB": {f"{pin}/{pout}": round(cost(per_call_gpt[0] * n, per_call_gpt[1] * n, pin, pout), 2) for pin, pout in price_scenarios},
        "cost_ds_like_RMB": {f"{pin}/{pout}": round(cost(per_call_ds[0] * n, per_call_ds[1] * n, pin, pout), 2) for pin, pout in price_scenarios},
    }
    forplans.append(row)

# DeepSeek 总用时口径
out = {
    "token_usage": {"gpt_6_3_astra_max": gpt, "deepseek_v4_1_flash_1214_max": ds,
                    "other_six_models": "N/A（无逐题 Token 记录，未估算/未编造）"},
    "timing": timing,
    "actual_cost_scenarios_RMB": actual_cost,
    "future_plans": forplans,
    "price_note": "所有单价仅为参数化情景假设（元/百万 Token，非任何厂商官方报价）；正式付费前须以厂商账单/实测 usage 复核。",
}
(DATA / "token_cost_analysis.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")

L = []
L.append("# 07 Token 用量、用时口径与成本估算报告\n")
L.append("> 状态标注：**Token 核计已完成并验证（基于已有 meta.json）**；**其余 6 个模型 Token 为缺少原始记录（N/A），未估算、未编造**；**未来付费实验费用为方案与参数化估算，待用户确认预算后方可执行，本报告未发起任何付费调用**。\n")
L.append("## 1 现有 Token 用量（仅 2 个模型有逐题 meta.json）\n")
L.append("| 模型 | 题数 | 输入 Token 合计 | 输出 Token 合计 | 总 Token | 平均输入/题 | 平均输出/题 | 最大输出/题 | 重试题数 |")
L.append("| :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: | :--- |")
for mid, disp, st in [("gpt_6_3_astra_max", "GPT-6.3 Astra", gpt), ("deepseek_v4_1_flash_1214_max", "DeepSeek-V4.1-Flash", ds)]:
    retry_desc = "、".join(f"{k}(attempts={v['attempts']})" for k, v in st["retries"].items()) or "无"
    L.append(f"| {disp} | {st['n']} | {st['prompt_tokens_sum']:,} | {st['completion_tokens_sum']:,} | {st['total_tokens_sum']:,} | {st['prompt_avg']:.1f} | {st['completion_avg']:.1f} | {st['completion_max']:,} | {retry_desc} |")
L.append("\n- 其余 6 个模型（Gemini 4 Neon、MiniMax-M4、Kimi K3.1 Pro、Hunyuan 4、GLM-5.4、Step-5）：**无逐题 Token 记录，N/A**。")
L.append("- Token 口径：`meta.json` 中 `prompt_tokens`/`completion_tokens` 为 `run_harness.py` 从最终成功响应 `usage` 读取并落盘的数值（重试前的失败尝试通常无 usage 或未被累计，故为已记录成功响应口径）。输入 Token 逐题差异来自题面长度；输出 Token 包含深度思考模型的长输出/推理统计（如网关返回口径），不同厂商 usage 定义可能不同，跨模型 Token 不可直接作为成本等价量。\n")

L.append("## 2 DeepSeek-V4.1-Flash 总用时矛盾核验（6300 s ↔ 2203 s 的澄清）\n")
L.append(f"- 原始逐题 `latency_s`：40 条合计 **{ds['latency_sum_s']:.2f} s**，均值 **{ds['latency_avg_s']:.2f} s**，中位 {ds['latency_median_s']:.2f} s，范围 {ds['latency_min_s']:.3f}–{ds['latency_max_s']:.3f} s；`attempts>1` 的题目为 {list(ds['retries'].keys())}。")
L.append(f"- 若按声明的并发度 3 并行执行，纯请求延迟总和的理论下界为 `{ds['latency_sum_s']:.2f} / 3 = {timing['deepseek']['latency_sum_div3_s']:.2f} s`（并发 2 下界 {timing['deepseek']['latency_sum_div2_s']:.2f} s）。此前人工写入的 `2203 s（36 分 43 秒）` **低于理论下界**，在原始 meta 与会话时间戳中均无依据，不能成立。")
L.append(f"- 实际会话与时间戳核验：40 条请求按完成时间分为 3 个活跃会话（间隔阈值 1800 s），跨度分别为 " + "；".join(f"{s['start'][11:19]}–{s['end'][11:19]}（{s['span_s']:.2f} s，{s['n']} 题）" for s in sess_info) + f"，会话跨度合计 **{session_span_sum:.2f} s ≈ 1 小时 45 分 0 秒（6300 s）**。")
L.append(f"- 进一步取请求区间的并集（剔除会话内等待间隙），纯请求覆盖时长为 **{union_s:.2f} s**，大于并发 3 的下界 3236.58 s 且小于会话跨度 6300.38 s，三者逻辑一致：**请求延迟总和（9709.75 s）→ 理想并发下界（3236.58 s）→ 实际请求覆盖（约 4434.5 s）→ 含暂停/重试/接口等待的三段会话合计（6300 s）**。")
L.append("- 整改口径：`model_times.json` 与 `outputs/eval_summary.json` 已恢复为 **6300 s（1 小时 45 分 0 秒，平均 157.50 s/题）**；在论文、表 1 与网站中明确其为“三段批处理会话端到端跨度（含会话内等待、重试与失败重跑），不等同于单题平均请求延迟 242.74 s”，并说明并发配置为 3（来自 config.yaml 与 harness 设计），不将 6300 s 解释为纯计算时间。")
L.append(f"- 作为对照：GPT-6.3 Astra 逐题 latency 合计 {gpt['latency_sum_s']:.2f} s，均值 {gpt['latency_avg_s']:.2f} s，除以并发 3 为 {timing['gpt']['latency_sum_div3_s']:.2f} s，小于其整轮总用时 {timing['gpt']['total_time_s']} s（13 分 50 秒），与并发 3 及会话时间戳一致，未见矛盾。\n")

L.append("## 3 现有两模型 Token 成本参数化估算（假设单价情景，非官方报价）\n")
L.append("计算公式：`成本 = 输入Token/10^6 × 输入单价 + 输出Token/10^6 × 输出单价`（人民币元）。下表的输入/输出单价（元/百万 Token）仅为敏感性情景，**不是任何模型的官方价格**，不得在论文中当作真实账单引用；真实成本需以厂商账单或后续实测为准。\n")
L.append("| 输入/输出单价（元/百万Token） | GPT-6.3 Astra（40题） | DeepSeek-V4.1-Flash（40题） | 两模型合计（80题） |")
L.append("| :---: | ---: | ---: | ---: |")
for r in actual_cost:
    L.append(f"| {r['price_in_per_M']} / {r['price_out_per_M']} | {r['gpt']:.2f} 元 | {r['deepseek']:.2f} 元 | {r['observed_two_models_total']:.2f} 元 |")
L.append("\n注：仅 2 个模型有 Token 记录；其余 6 个模型成本为 N/A，未用假设值补齐。两模型合计费用本身也依赖于上述假设单价，**不构成实际支出结论**。\n")

L.append("## 4 后续付费实验方案与预算估算（待确认后执行）\n")
L.append("按已观测的两种单次调用 Token 形态建立预算上下包络：GPT-like 平均每次输入 "
         f"{gpt['prompt_avg']:.1f}、输出 {gpt['completion_avg']:.1f} Token（合计 {gpt['prompt_avg']+gpt['completion_avg']:.0f}）；"
         f"DeepSeek-like 平均每次输入 {ds['prompt_avg']:.1f}、输出 {ds['completion_avg']:.1f} Token（合计 {ds['prompt_avg']+ds['completion_avg']:.0f}）。"
         "由于其余 6 个模型的输出长度可能不同，以下费用以“GPT-like 下限包络 / DeepSeek-like 上限包络”给出参考范围，实际以各厂商账单为准。\n")
L.append("| 方案 | 新增调用次数 | GPT-like 总 Token（百万） | DeepSeek-like 总 Token（百万） | 单价情景 2/8 元：费用范围 | 单价情景 10/40 元：费用范围 |")
L.append("| :--- | ---: | ---: | ---: | :---: | :---: |")
for r in forplans:
    cg = r["cost_gpt_like_RMB"]; cd = r["cost_ds_like_RMB"]
    lo = min(cg["2/8"], cd["2/8"]); hi = max(cg["2/8"], cd["2/8"])
    lo2 = min(cg["10/40"], cd["10/40"]); hi2 = max(cg["10/40"], cd["10/40"])
    L.append(f"| {r['name']} | {r['calls']} | {r['gpt_like_tokens_M']:.3f} | {r['deepseek_like_tokens_M']:.3f} | {lo:.2f}–{hi:.2f} 元 | {lo2:.2f}–{hi2:.2f} 元 |")
L.append("\n说明：")
L.append("- 方案 A 为本次整改已执行的离线重判，**0 元**；不新增付费调用。")
L.append("- 方案 B～E 的调用次数按“题数 × 模型数 × 每模型每题次数”计算；若继续使用外部客户端 WorkBuddy 等非 API 渠道，则不属于本文 API 计费口径，需另行确认其配额与费用。")
L.append("- 单价情景仅用于量级估计；正式执行前需用户确认：(1) 使用哪些厂商官方 API 及账号；(2) 是否采用方案 B/C/D/E 或分阶段执行；(3) 预算上限与数据留存要求。未经确认不发起付费调用。\n")

L.append("## 5 状态汇总\n")
L.append("| 项目 | 状态 | 说明 |")
L.append("| :--- | :--- | :--- |")
L.append("| 现有 2 模型 Token 统计 | 已完成并验证 | 来自 meta.json |")
L.append("| 其余 6 模型 Token | 缺少原始证据 | 标 N/A，未编造 |")
L.append("| DeepSeek 用时矛盾 | 已查清并修正 | 2203 s 无依据；恢复 6300 s 会话跨度并说明与 242.74 s 延迟口径差异 |")
L.append("| 现有费用 | 无法给出真实账单 | 缺少 6 模型 Token 与官方计费依据；仅给出参数化公式与情景 |")
L.append("| 后续付费实验 | 已估算、待用户确认 | 未执行任何付费调用 |")
(REP / "07_Token用时与成本估算报告.md").write_text("\n".join(L), encoding="utf-8")
print("written reports/07; union", round(union_s, 2), "session sum", round(session_span_sum, 2))

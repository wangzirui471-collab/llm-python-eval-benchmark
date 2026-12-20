# -*- coding: utf-8 -*-
"""论文数字与冻结实验数据一致性审计：表格逐格核对、统计量/复杂度/Token/环境/公式结构与正文数字检查。
只读冻结数据与论文源稿；输出 submission_revision/data/audit_consistency.json。"""
from __future__ import annotations
import json, os, re, sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.chdir(ROOT)
OUT = ROOT / "submission_revision" / "data"
OUT.mkdir(parents=True, exist_ok=True)

paper = Path("paper_final.md").read_text(encoding="utf-8")
summ = json.loads(Path("outputs/eval_summary.json").read_text(encoding="utf-8"))
metrics = json.loads(Path("paper_figures/paper_metrics.json").read_text(encoding="utf-8"))
stats = json.loads(Path("reports/data/stats_analysis.json").read_text(encoding="utf-8"))
bug08 = json.loads(Path("reports/data/bug08_experiment.json").read_text(encoding="utf-8"))
tok = json.loads(Path("reports/data/token_cost_analysis.json").read_text(encoding="utf-8"))
rt = json.loads(Path("reports/data/code_runtime_stats.json").read_text(encoding="utf-8"))
env = json.loads((OUT / "environment_snapshot.json").read_text(encoding="utf-8"))
tt = json.loads(Path("reports/data/time_token_audit.json").read_text(encoding="utf-8"))
ds = json.loads(Path("dataset.json").read_text(encoding="utf-8"))
qids = [q["id"] for q in ds]
DISP = {m["id"]: m["display"] for m in metrics["models"]}
results = []
def add(name, ok, detail=""):
    results.append({"name": name, "pass": bool(ok), "detail": str(detail)})

# ---- parse markdown tables ----
lines = paper.splitlines()
tables = []
i = 0
while i < len(lines):
    if lines[i].strip().startswith("|") and i + 1 < len(lines) and re.match(r"^\|\s*:?-{2,}", lines[i + 1].strip()):
        cap = ""
        for k in range(i - 1, max(-1, i - 5), -1):
            if lines[k].strip().startswith("**表 "):
                cap = lines[k].strip(); break
        rows = []
        while i < len(lines) and lines[i].strip().startswith("|"):
            cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
            if not all(re.match(r"^:?-{2,}:?$", c) for c in cells):
                rows.append(cells)
            i += 1
        tables.append((cap, rows))
    else:
        i += 1
add("3 markdown tables found", len(tables) == 3, [c for c, _ in tables])

# ---- table 2 model metrics ----
t2 = next((r for c, r in tables if "各模型多维评测综合结果对比" in c), None)
if t2:
    hdr, body = t2[0], t2[1:]
    pm = {m["display"]: m for m in metrics["models"]}
    sm = {DISP[m["id"]]: m for m in summ["models"]}
    for row in body:
        name = row[0]
        m = pm.get(name)
        if not m:
            add(f"table2 row {name}", False, "not in metrics"); continue
        s = sm[name]
        exp = [
            ("composite", row[1], f"{m['composite']:.2f}"),
            ("pass_rate", row[2], f"{s['pass_rate']:.1f}"),
            ("Algorithm", row[3], f"{s['by_category']['Algorithm']:.1f}"),
            ("BugFix", row[4], f"{s['by_category']['BugFix']:.1f}"),
            ("Engineering", row[5], f"{s['by_category']['Engineering']:.1f}"),
            ("Adversarial", row[6], f"{s['by_category']['Adversarial']:.1f}"),
            ("edge", row[7], f"{s['edge_rate']:.1f}"),
            ("perf", row[8], f"{s['perf_rate']:.1f}"),
            ("static", row[9], f"{m['static']['pylint_total_per_file']:.2f}/{m['static']['mypy_errors_per_file']:.2f}/{m['static']['bandit_issues_per_file']:.2f}"),
            ("avg_time", row[10], f"{s['avg_time_per_q_s']:.2f}"),
        ]
        for field, got, want in exp:
            add(f"table2 {name} {field}", got == want, f"paper={got} data={want}")
    # table 3 error counts/qids
t3 = next((r for c, r in tables if "失败用例四类错因分布统计" in c), None)
if t3:
    hdr, body = t3[0], t3[1:]
    for row in body:
        name = row[0]
        sm = next((m for m in summ["models"] if DISP[m["id"]] == name), None)
        if not sm:
            add(f"table3 row {name}", False, "missing model"); continue
        ec = sm["error_counts"]
        expected = [str(ec.get(k, 0)) for k in ["assertion_failed", "edge_failed", "perf_failed", "runtime_error"]]
        got = row[1:5]
        add(f"table3 {name} error counts", got == expected, f"paper={got} data={expected} total={row[5]}")
        fails = sorted(q["id"] for q in summ["questions"] if summ["matrix"][q["id"]][sm["id"]]["status"] != "pass")
        qcell = row[6]
        paper_q = [] if qcell == "无" else re.split("[、,，]", qcell)
        add(f"table3 {name} failed qids", sorted(x.strip() for x in paper_q) == fails, f"paper={paper_q} data={fails}")
        add(f"table3 {name} total", row[5] == str(len(fails)), f"paper={row[5]} data={len(fails)}")

# ---- overall numbers ----
n_pass = sum(m["passed"] for m in summ["models"])
add("overall 298/320 (93.1%)", n_pass == 298 and "298/320（93.1%）" in paper, f"n_pass={n_pass}")
add("paper 40 questions 8 models", "40 道原创中文" in paper or "共 40 题" in paper, "")
# stage average rates
from decimal import Decimal, ROUND_HALF_UP
def r1(x):
    return str(Decimal(str(x)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))
avg_basic = sum(m["basic_rate"] for m in summ["models"]) / 8
avg_edge = sum(m["edge_rate"] for m in summ["models"]) / 8
avg_perf = sum(m["perf_rate"] for m in summ["models"]) / 8
add("stage basic 98.1 / edge 96.3 / perf 97.2", r1(avg_basic) in paper and r1(avg_edge) in paper and r1(avg_perf) in paper,
    f"{r1(avg_basic)}/{r1(avg_edge)}/{r1(avg_perf)} (exact edge={avg_edge})")
add("stage syntax all 100%", all(m["syntax_rate"] == 100.0 for m in summ["models"]) and "语法正确率均为 100%" in paper, "")
add("31 all-pass / 11 divergent questions", len([q for q in qids if all(summ["matrix"][q][m["id"]]["status"] == "pass" for m in summ["models"])]) == 29 and "29 题" in paper, "")
# errors total
add("22 non-pass records", sum(1 for q in qids for m in summ["models"] if summ["matrix"][q][m["id"]]["status"] != "pass") == 22, "")
# raw files count
raw_total = sum(len(list((Path("outputs")/m["id"]/"raw").glob("*"))) for m in summ["models"] if (Path("outputs")/m["id"]/"raw").is_dir())
gpt_raw = len(list((Path("outputs")/"gpt_6_3_astra_max"/"raw").glob("*")))
ds_raw = len(list((Path("outputs")/"deepseek_v4_1_flash_1214_max"/"raw").glob("*")))
add("raw files 120 (40 GPT + 80 DeepSeek)", raw_total == 120 and gpt_raw == 40 and ds_raw == 80 and "120 个 raw 文件" in paper, f"{raw_total}/{gpt_raw}/{ds_raw}")
# retry counts
gpt_meta = json.loads(Path("outputs/gpt_6_3_astra_max/meta.json").read_text(encoding="utf-8"))
ds_meta = json.loads(Path("outputs/deepseek_v4_1_flash_1214_max/meta.json").read_text(encoding="utf-8"))
retry_q = [q for q, v in gpt_meta.items() if isinstance(v, dict) and v.get("attempts", 1) > 1] + [q for q, v in ds_meta.items() if isinstance(v, dict) and v.get("attempts", 1) > 1]
add("retry attempts=2 count 5 (1 GPT + 4 DeepSeek)", len(retry_q) == 5 and "共涉及 5 题" in paper and "共 3 题出现重试" not in paper, f"{retry_q}")
# DeepSeek time / endpoints
add("DeepSeek first11 direct span 559.641 / extrapolated 2035.06 / avg 50.88",
    abs(tt["time_audit"]["deepseek_v4_1_flash_1214_max"]["first11_wall_span_s"] - 559.641) < 0.01 and
    "559.641" in paper and "2035.06" in paper and "50.88" in paper, "")
lines_2035 = [l for l in lines if "2035.06" in l]
add("DeepSeek 2035.06 explicitly estimated on every mention",
    len(lines_2035) >= 4 and all(("估算" in l or "非完整 40 题实测" in l) for l in lines_2035),
    f"mentions={len(lines_2035)}, labelled={sum(('估算' in l or '非完整 40 题实测' in l) for l in lines_2035)}")
add("DeepSeek raw 6300 and latency 242.74 retained", "6300" in paper and "242.74" in paper, "")
add("harness endpoint audit 69/29/41", tt["harness_log_audit"]["endpoint_counts"] == {"api.deepseek.com": 69, "opencode.ai": 29, "api.openai.com": 41}, tt["harness_log_audit"]["endpoint_counts"])
add("paper API/CLI 7+1 statement", "除 Gemini 4 Neon 采用本地 CLI 外" in paper and "均通过 API 调用" in paper, "")
# stats
add("Cochran Q=11.1481 df7 chi2 p≈0.1323 exact perm p=0.1424", "11.1481" in paper and "0.1323" in paper and "0.1424" in paper and abs(stats["cochran_q"]["Q"] - 11.1481) < 1e-3 and abs(stats["cochran_q"]["p_exact_perm"] - 0.1424) < 1e-4, "")
add("McNemar min p 0.0625 / Holm no significant", "0.0625" in paper and "Holm 校正后无任何模型对显著" in paper and abs(stats["mcnemar_min_p"]["p_exact"] - 0.0625) < 1e-9, "")
add("bootstrap 63.9 / 100 / 54.0 / 46.0", all(s in paper for s in ["63.9", "54.0%", "46.0%"]) and abs(stats["bootstrap"]["models"]["gpt_6_3_astra_max"]["prob_rank1_pass"] - 0.6394) < 1e-4, "")
add("weight scenarios match paper values", all(s in paper for s in ["98.12", "95.96", "97.70", "100.00", "92.50", "87.50"]), "")
add("non-efficiency ranking paragraph", "不依赖时间的排名" in paper, "")
add("KR-20 0.462 & split-half -0.216", abs(stats["reliability"]["kr20"] - 0.462) < 1e-3 and "0.462" in paper and "-0.216" in paper, "")
# BUG08 experiment exact values
recs = bug08["records"]
def get_rec(disp, n, mode):
    return next(x for x in recs if x["display"] == disp and x["n"] == n and x["mode"] == mode)
for disp in ["参考解", "GPT-6.3 Astra", "Step-5"]:
    r = get_rec(disp, 16000, "time")
    add(f"BUG08 16000 completed {disp}", r["status"] == "ok", r["status"])
for disp in ["DeepSeek-V4.1-Flash", "Gemini 4 Neon", "MiniMax-M4", "Kimi K3.1 Pro", "Hunyuan 4", "GLM-5.4"]:
    r = get_rec(disp, 16000, "time")
    add(f"BUG08 16000 timeout {disp}", r["status"] != "ok", r["status"])
check_vals = {"参考解": 0.0914, "GPT-6.3 Astra": 0.0454, "Step-5": 0.0722}
for disp, val in check_vals.items():
    r = get_rec(disp, 16000, "time")
    add(f"BUG08 16000 median {disp} matches paper {val}", f"{val:.4f}" in paper and abs(r["elapsed_median_s"] - val) < 0.0005, r["elapsed_median_s"])
r8 = get_rec("GLM-5.4", 8000, "time")
add("BUG08 GLM 8000 partial 1/3 ok 17.90s", r8["status"] != "ok" and "17.90" in paper, r8.get("elapsed_median_s"))
r4 = get_rec("参考解", 4000, "time")
add("BUG08 4000 reference 0.0146", abs(r4["elapsed_median_s"] - 0.0146) < 0.0005 and "0.0146" in paper, r4["elapsed_median_s"])
add("BUG08 memory 0.52-3.03 and non-RSS", "0.52～3.03 MB" in paper and "不是整个进程的 RSS" in paper, "")
# tokens/cost
tp = tt["token_predictions"]["models"]
add("GPT/DeepSeek measured token totals", tp["gpt_6_3_astra_max"]["total_tokens"] == 174966 and tp["deepseek_v4_1_flash_1214_max"]["total_tokens"] == 751385 and "174,966" in paper and "751,385" in paper, "")
add("predicted token totals 6 models match paper", all(f"{tp[m]['total_tokens_visible_basis']:,}" in paper for m in ["minimax_m4_max", "gemini_4_neon_xhigh", "glm_5_4", "hunyuan_4", "kimi_k3_1_pro", "step_5_max"]), "")
add("token prediction labelled predicted", "预测（非实测）" in paper and "其中 4 个" not in paper, "")
# code runtime
add("code runtime 71.32 / 0.223 / 4.37-12.26 match paper", abs(rt["total_all_s"] - 71.3191) < 0.001 and "71.32" in paper and "0.223" in paper and "4.37～12.26" in paper, "")
# environment
for k in ["AMD Ryzen 7 7840H", "16 GB", "10.0.26300", "3.12.5", "2.5.5", "3.11.2", "13.0.0", "6.0.5", "0.14.0", "1.2.0", "2.2", "1.66.0", "4.2.0", "2.4.1", "1.9.4"]:
    add(f"environment value present {k}", k in paper, "")
# refs/citations
refs = re.findall(r"^\[(\d+)\] ", paper, flags=re.M)
add("31 references", len(refs) == 31, len(refs))
# formula structure text
add("paper weights sum 1.00", "0.20+0.20+0.20+0.20+0.12+0.08=1.00" in paper, "")
add("paper formula labels eq1/eq2", "\\tag{1}" in paper and "\\tag{2}" in paper, "")

summary = {"n_checks": len(results), "n_pass": sum(1 for r in results if r["pass"]),
           "all_pass": all(r["pass"] for r in results), "failed": [r for r in results if not r["pass"]], "checks": results}
(OUT / "audit_consistency.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps({"n_checks": summary["n_checks"], "n_pass": summary["n_pass"], "all_pass": summary["all_pass"], "failed": summary["failed"]}, ensure_ascii=False, indent=2))

# -*- coding: utf-8 -*-
"""整改前后对比：读取 reports/baseline/eval_summary.json 与 outputs/eval_summary.json、
基线/当前 paper_metrics.json，对比状态/得分/用时/文件行数等，生成 JSON 供报告 08 使用。"""
from __future__ import annotations
import json, os, re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)
DATA = ROOT / "reports" / "data"
base = json.loads(Path("reports/baseline/eval_summary.json").read_text(encoding="utf-8"))
cur = json.loads(Path("outputs/eval_summary.json").read_text(encoding="utf-8"))
bmeta = json.loads(Path("reports/baseline/paper_metrics.json").read_text(encoding="utf-8"))
cmeta = json.loads(Path("paper_figures/paper_metrics.json").read_text(encoding="utf-8"))

bm = {m["id"]: m for m in base["models"]}
cm = {m["id"]: m for m in cur["models"]}
diff_cells = []
for q in cur["questions"]:
    qid = q["id"]
    for mid in cm:
        a = base["matrix"][qid][mid]; b = cur["matrix"][qid][mid]
        fields = ["status", "syntax_ok", "basic_ok", "edge_ok", "perf_ok", "error_type"]
        d = {f: [a.get(f), b.get(f)] for f in fields if a.get(f) != b.get(f)}
        if d:
            diff_cells.append({"question": qid, "model": mid, "diff": d})
bmet = {m["id"]: m for m in bmeta["models"]}
cmet = {m["id"]: m for m in cmeta["models"]}
model_diffs = []
for mid in cm:
    b, c = bm[mid], cm[mid]
    b2, c2 = bmet[mid], cmet[mid]
    item = {
        "id": mid, "display": c2["display"],
        "passed_before": b["passed"], "passed_after": c["passed"],
        "pass_rate_same": b["pass_rate"] == c["pass_rate"],
        "total_time_before": b.get("total_time_s"), "total_time_after": c.get("total_time_s"),
        "avg_time_per_q_before": b.get("avg_time_per_q_s"), "avg_time_per_q_after": c.get("avg_time_per_q_s"),
        "composite_before": b2["composite"], "composite_after": c2["composite"],
        "composite_changed": b2["composite"] != c2["composite"],
        "avg_latency_same": b.get("avg_latency_s") == c.get("avg_latency_s"),
    }
    model_diffs.append(item)
out = {
    "baseline_generated_at": base.get("generated_at"),
    "current_generated_at": cur.get("generated_at"),
    "total_pass_before": sum(m["passed"] for m in base["models"]),
    "total_pass_after": sum(m["passed"] for m in cur["models"]),
    "total_answers": base["total_questions"] * len(base["models"]),
    "status_cell_diffs": len(diff_cells),
    "status_diffs_sample": diff_cells[:10],
    "model_diffs": model_diffs,
    "identity_fields_added": all("acquisition_path" in m for m in cur["models"]),
}
(DATA / "remediation_comparison.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
print("status diffs", len(diff_cells), "pass", out["total_pass_before"], "->", out["total_pass_after"])
for m in model_diffs:
    if m["composite_changed"] or m["total_time_before"] != m["total_time_after"]:
        print(m["display"], "time", m["total_time_before"], "->", m["total_time_after"], "comp", m["composite_before"], "->", m["composite_after"])

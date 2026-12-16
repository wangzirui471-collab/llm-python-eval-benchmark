# -*- coding: utf-8 -*-
"""V1.0 投稿前冻结校验：记录 40 题题库、320 份作答、原始日志/元数据及关键论文文件的 SHA256 清单。
不修改任何数据文件。"""
from __future__ import annotations
import csv, hashlib, json, os, sys, zipfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.chdir(ROOT)
OUT = ROOT / "submission_revision"
DATA = OUT / "data"
DATA.mkdir(parents=True, exist_ok=True)

MODELS = ["gpt_6_3_astra_max", "deepseek_v4_1_flash_1214_max", "minimax_m4_max", "gemini_4_neon_xhigh",
          "glm_5_4", "hunyuan_4", "kimi_k3_1_pro", "step_5_max"]

def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()

dataset = json.loads(Path("dataset.json").read_text(encoding="utf-8"))
qids = [q["id"] for q in dataset]
assert len(qids) == 40 and len(set(qids)) == 40

rows = []
def add(group, p: Path):
    if p.is_file():
        rows.append({"group": group, "relative_path": str(p.as_posix()), "size_bytes": p.stat().st_size, "sha256": sha256(p)})

# 题库与来源
for f in ["dataset.json", "sources.md", "model_times.json", "config.yaml", "harness.log"]:
    add("frozen_experiment", Path(f))
# 模型作答/元数据/原始响应/eval_summary
add("frozen_experiment", Path("outputs/eval_summary.json"))
answer_files = []
for mid in MODELS:
    for qid in qids:
        p = Path("outputs") / mid / (qid + ".py")
        assert p.is_file(), f"missing {p}"
        add("frozen_model_answer", p)
        answer_files.append(p)
    for name in ["meta.json"]:
        p = Path("outputs") / mid / name
        if p.is_file(): add("frozen_experiment", p)
    raw = Path("outputs") / mid / "raw"
    if raw.is_dir():
        for p in sorted(raw.rglob("*")):
            if p.is_file(): add("frozen_raw", p)
# 题目源构建文件（留档，不作为当前冻结数据）
for p in sorted(Path("dataset_src").rglob("*")) if Path("dataset_src").is_dir() else []:
    if p.is_file(): add("dataset_src", p)
# 关键脚本/论文/图表基线文件
for group, patterns in [
    ("scripts", ["eval_scorer.py", "run_harness.py", "analyze_paper_data.py", "analyze_stats.py", "analyze_tokens_cost.py", "analyze_code_runtime.py", "recompute_time_tokens.py", "experiment_bug08.py", "analyze_bug08.py", "build_paper_docx.py", "build_paper_pdf.py"]),
    ("paper_baseline", ["paper_final.md", "paper_final.docx", "paper_final.pdf", "paper_QA_report.txt"]),
    ("figure_baseline", [p.as_posix() for p in sorted(Path("paper_figures").glob("*")) if p.is_file()]),
]:
    for f in patterns:
        p = Path(f)
        if p.is_file(): add(group, p)

manifest = OUT / "frozen_manifest_sha256.csv"
with open(manifest, "w", newline="", encoding="utf-8-sig") as f:
    w = csv.DictWriter(f, fieldnames=["group", "relative_path", "size_bytes", "sha256"])
    w.writeheader(); w.writerows(rows)

# 题库题目自身逐题哈希
qrows = []
for q in dataset:
    qrows.append({"id": q["id"], "category": q["category"], "difficulty": q["difficulty"],
                  "chapter": q.get("chapter", ""), "prompt_sha256": hashlib.sha256(q.get("prompt", "").encode("utf-8")).hexdigest(),
                  "test_code_sha256": hashlib.sha256(q.get("test_code", "").encode("utf-8")).hexdigest(),
                  "reference_sha256": hashlib.sha256(q.get("reference_solution", "").encode("utf-8")).hexdigest()})
with open(OUT / "frozen_questions_40.csv", "w", newline="", encoding="utf-8-sig") as f:
    w = csv.DictWriter(f, fieldnames=list(qrows[0].keys())); w.writeheader(); w.writerows(qrows)

summary = {
    "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    "dataset_json_sha256": sha256(Path("dataset.json")),
    "eval_summary_sha256": sha256(Path("outputs/eval_summary.json")),
    "model_times_sha256": sha256(Path("model_times.json")),
    "config_yaml_sha256": sha256(Path("config.yaml")),
    "harness_log_sha256": sha256(Path("harness.log")),
    "n_questions": len(dataset),
    "n_models": len(MODELS),
    "n_answer_files": len(answer_files),
    "answer_files_all_present": len(answer_files) == 320,
    "manifest_rows": len(rows),
    "groups": {g: sum(1 for r in rows if r["group"] == g) for g in sorted(set(r["group"] for r in rows))},
    "note": "本清单在 V1.0 投稿前整改开始时生成；后续修改只允许发生在论文稿件、分析/报告/图表脚本与交付报告中，禁止修改 frozen_* 所列数据与作答。",
}
(OUT / "frozen_manifest_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps(summary, ensure_ascii=False, indent=2))

# 备份当前工作区（排除 .env/.git/缓存/大临时文件之外的无关目录仍保留数据）
backup = Path(r"C:\Users\21203\Desktop\论文V1.0冻结备份_20261217.zip")
skip_dirs = {".git", ".mypy_cache", "__pycache__", ".venv", "node_modules", ".idea"}
skip_files = {".env"}
n = 0
with zipfile.ZipFile(backup, "w", zipfile.ZIP_DEFLATED) as z:
    for dp, dns, fns in os.walk(ROOT):
        dns[:] = [d for d in dns if d not in skip_dirs]
        for fn in fns:
            if fn in skip_files: continue
            p = Path(dp) / fn
            try:
                z.write(p, p.relative_to(ROOT).as_posix()); n += 1
            except Exception:
                pass
print("backup", backup, "files", n, "MB", round(backup.stat().st_size / 1024 / 1024, 2))

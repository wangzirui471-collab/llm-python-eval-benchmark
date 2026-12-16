# -*- coding: utf-8 -*-
"""校验冻结数据（40题题库、320份作答、原始日志/元数据等）当前 SHA256 是否与 freeze_audit.py 生成的清单一致。
仅校验，不修改任何文件。"""
from __future__ import annotations
import csv, hashlib, json, os, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
os.chdir(ROOT)
OUT = ROOT / "submission_revision"
DATA = OUT / "data"
IMMUTABLE_GROUPS = {"frozen_experiment", "frozen_model_answer", "frozen_raw", "dataset_src"}

def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()

rows = list(csv.DictReader((OUT / "frozen_manifest_sha256.csv").open(encoding="utf-8-sig")))
checked = 0; mismatches = []; missing = []
for r in rows:
    if r["group"] not in IMMUTABLE_GROUPS:
        continue
    checked += 1
    p = Path(r["relative_path"])
    if not p.is_file():
        missing.append(r["relative_path"]); continue
    h = sha256(p)
    if h != r["sha256"]:
        mismatches.append({"path": r["relative_path"], "expected": r["sha256"], "actual": h})
summary = {
    "immutable_groups": sorted(IMMUTABLE_GROUPS),
    "checked_files": checked,
    "missing": missing[:20],
    "missing_count": len(missing),
    "mismatch_count": len(mismatches),
    "mismatches": mismatches[:20],
    "all_frozen_files_intact": (len(missing) == 0 and len(mismatches) == 0),
}
(DATA / "freeze_verification_post.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps(summary, ensure_ascii=False, indent=2))
sys.exit(0 if summary["all_frozen_files_intact"] else 1)

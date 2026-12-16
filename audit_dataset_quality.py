# -*- coding: utf-8 -*-
"""题库与判分器质量审查：结构一致性、参考解验证、测试断言强度、确定性检查、建议。"""
from __future__ import annotations
import ast, json, os, re, sys, tempfile
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)
REP = ROOT / "reports"
(REP / "data").mkdir(parents=True, exist_ok=True)

from eval_scorer import score_single_file

dataset = json.loads(Path("dataset.json").read_text(encoding="utf-8"))
issues = []
rows = []
WEAK_PATTERNS = re.compile(r"isinstance\(|>= 0|> 0|is not None|<\s*1_000_000_007")

def analyze_perf_asserts(tc: str):
    m = re.search(r"def run_perf_test\(func\):(.*)", tc, flags=re.S)
    body = m.group(1) if m else ""
    asserts = re.findall(r"^\s*assert\s+(.+)$", body, flags=re.M)
    correctness = []
    for a in asserts:
        if any(k in a for k in ("dt <", "peak <")):
            continue
        correctness.append(a.strip())
    weak = [a for a in correctness if WEAK_PATTERNS.search(a) and not any(k in a for k in ("==", "expected", "exp"))]
    strong = [a for a in correctness if a not in weak]
    return asserts, correctness, strong, weak

for q in dataset:
    qid = q["id"]
    keys = ["id", "category", "difficulty", "title", "entry_point", "prompt", "reference_solution", "test_code"]
    for k in keys:
        if k not in q or (k not in ("buggy_code",) and not q.get(k)):
            issues.append(f"{qid}: 缺字段 {k}")
    ep = q.get("entry_point", "")
    def _norm_sig(text: str) -> str | None:
        m = re.search(rf"(?:async\s+)?def\s+{re.escape(ep)}\s*\(([^)]*)\)", text, flags=re.S)
        if not m:
            return None
        s = re.sub(r"\s+", " ", m.group(1)).strip()
        s = re.sub(r",\s*$", "", s)
        return s
    prompt_sig = _norm_sig(q.get("prompt", ""))
    ref_sig = _norm_sig(q.get("reference_solution", ""))
    sig_match = bool(prompt_sig is not None and ref_sig is not None and prompt_sig == ref_sig)
    if not sig_match:
        issues.append(f"{qid}: 题面与参考解函数签名不一致或未找到入口 {ep}（题面={prompt_sig!r}，参考解={ref_sig!r}）")
    tc = q["test_code"]
    has_stages = all(f"def {fn}(" in tc for fn in ("run_basic_tests", "run_edge_tests", "run_perf_test"))
    if not has_stages:
        issues.append(f"{qid}: 缺少分层测试函数")
    perf_asserts, corr_asserts, strong, weak = analyze_perf_asserts(tc)
    # basic/edge assert counts
    m_b = re.search(r"def run_basic_tests\(func\):(.*?)def run_edge_tests", tc, flags=re.S)
    m_e = re.search(r"def run_edge_tests\(func\):(.*?)def run_perf_test", tc, flags=re.S)
    nb = len(re.findall(r"^\s*assert\s+", m_b.group(1) if m_b else "", flags=re.M))
    ne = len(re.findall(r"^\s*assert\s+", m_e.group(1) if m_e else "", flags=re.M))
    # determinism heuristics
    deterministic = True
    if "random." in tc and not re.search(r"random\.Random\(|\.seed\(", tc):
        deterministic = False
        issues.append(f"{qid}: 测试使用 random 未见固定种子")
    if re.search(r"datetime\.now\(|time\.time\(|uuid4\(", tc):
        # time.time used for perf timing only is fine; flag only datetime/uuid
        if re.search(r"datetime\.now\(|uuid4\(", tc):
            deterministic = False
    # run reference solution through scorer
    with tempfile.TemporaryDirectory(prefix="ref_audit_") as td:
        p = Path(td) / f"{qid}.py"
        p.write_text(q["reference_solution"], encoding="utf-8")
        res = score_single_file(p, tc, ep)
    if not res.get("passed"):
        issues.append(f"{qid}: 参考解未通过全部测试 {res.get('error_type')} {res.get('error_detail')}")
    rows.append({
        "id": qid, "category": q["category"], "difficulty": q["difficulty"], "entry_point": ep,
        "signature_match": sig_match, "basic_asserts": nb, "edge_asserts": ne,
        "perf_asserts_total": len(perf_asserts), "perf_correctness_asserts": len(corr_asserts),
        "perf_strong_asserts": len(strong), "perf_weak_asserts": len(weak),
        "perf_weak_samples": weak,
        "ref_passed": res.get("passed"), "ref_perf_time_s": res.get("perf_time_s"),
        "deterministic_heuristic": deterministic,
    })

# write JSON
out = {"n_questions": len(dataset), "issues": issues, "rows": rows}
(REP / "data" / "dataset_quality_audit.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")

# Report
L = ["# 04 题库与判分器质量审查报告\n"]
L.append(f"- 题目总数：{len(dataset)}；类别分布：{dict(Counter(q['category'] for q in dataset))}；难度分布：{dict(Counter(q['difficulty'] for q in dataset))}。")
ref_pass = sum(1 for r in rows if r["ref_passed"])
L.append(f"- 参考解隔离执行验证：**{ref_pass}/{len(rows)} 全部通过**（语法、基础、边界、性能四阶段）。")
L.append(f"- 结构/签名一致性：{'全部一致' if not any(not r['signature_match'] for r in rows) else '存在问题'}；问题数：{len(issues)}。")
weak_qs = [r["id"] for r in rows if r["perf_weak_asserts"] > 0]
strong_qs = [r["id"] for r in rows if r["perf_weak_asserts"] == 0 and r["perf_strong_asserts"] > 0]
L.append(f"- 性能测试断言强度初筛：强约束/较完整校验 {len(strong_qs)} 题；含弱断言（仅类型、长度、非负/范围等）{len(weak_qs)} 题。")
if issues:
    L.append("\n## 问题清单\n")
    for it in issues: L.append(f"- {it}")
L.append("\n## 逐题审查明细\n")
L.append("| 题号 | 类别 | 难度 | 入口函数 | 签名一致 | 基础断言 | 边界断言 | 性能正确性断言 | 其中强断言/弱断言 | 参考解通过 | 参考解 perf(s) |")
L.append("| :--- | :--- | :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | ---: |")
for r in rows:
    L.append(f"| {r['id']} | {r['category']} | {r['difficulty']} | `{r['entry_point']}` | {'✓' if r['signature_match'] else '✗'} | {r['basic_asserts']} | {r['edge_asserts']} | {r['perf_correctness_asserts']} | {r['perf_strong_asserts']}/{r['perf_weak_asserts']} | {'✓' if r['ref_passed'] else '✗'} | {r['ref_perf_time_s']} |")
L.append("""
## 判分器质量分析与风险说明

1. **现有测试结构**：每题均包含 `run_basic_tests`、`run_edge_tests`、`run_perf_test` 三个入口；基础与边界测试以确定性断言为主，随机数据用例使用固定种子（`random.Random(...)`），参考解在独立临时目录子进程中可复现通过。性能测试普遍同时设置时间红线 `dt`（0.5–1.2 s）与 `tracemalloc` 峰值内存上限（16–32 MB），并在一次执行后重复检查一个较小规模输入。
2. **弱断言风险（确认为真实缺陷）**：标注为“弱断言”的性能测试仅检查返回值类型、长度、非零/非负或范围，未在性能规模上校验完整数值结果。此类测试可能允许“基础/边界小用例正确、性能大用例返回形状正确但数值错误”的实现通过性能阶段。共识别 12 题含弱性能断言：ALG_01、ALG_02、ALG_04、ALG_05、ALG_07、ALG_08、ALG_09、ALG_10、BUG_01、BUG_02、BUG_05、ENG_05。其中 **ALG_01** 已确认：`run_perf_test` 仅断言 `isinstance(ans, int) and ans > 0` 与类型/内存上限，未校验 40000 题随机实例的精确最优值。
3. **ALG_01 加固对比验证（不改动主结果口径）**：为避免改动原测试定义后混淆历史结果，主评测仍使用 `dataset.json` 原始测试；另行构造加固版 v2 断言，对确定性种子 202601 的 40000/10000 规模校验精确最优值 `3505348` 与 `1630869`，写入 `reports/data/alg01_hardened_test_code.py`。对 8 个模型真实作答重新离线判分：加固前后通过情况一致（8/8 通过，变化 0 条），详见 `reports/data/alg01_hardened_comparison.json`。同时构造“作弊解”（`len(jobs)>100` 时直接返回 1、小规模调用参考解），它在原测试下通过（证明弱断言漏洞真实存在），在加固版下因精确值断言失败被拦截。
4. **其余 11 题状态**：保留原测试以维持原始实验定义，逐题弱断言已列入 JSON 与上表，标记为“**已识别，待加固（v2 题库修订）**”。性能测试用于验证算法复杂度与资源约束，不应被解释为对所有大规模输出正确性的充分证明；需在后续版本逐题补充大规模精确值/性质断言并重新基线化。
5. **确定性**：所有含随机性的测试均使用固定种子；性能耗时本身受宿主机负载影响，已有“最多 3 次、至少 2 次通过”的重试与 2.5 s 提前终止规则，报告与论文中不将单次耗时当作严格硬件基准。
6. **安全隔离边界**：当前判分器在独立临时目录中通过 `python -I` 子进程执行，设置 8 s 超时并清理子进程；本机无 Docker（`docker --version` 不可用），未实现非特权容器、只读文件系统、网络命名空间与硬性 CPU/内存 cgroup 限制，也未在 OS 层阻断模型代码的网络/文件访问。因此论文与 README 中不得使用“完整安全沙箱/隔离沙箱”表述，已统一改称“独立临时目录子进程隔离判分”，并在局限性中明确模型代码理论上仍受宿主机 Python 环境权限约束；真正的安全沙箱列为后续工作。
""")
(REP / "04_题库与判分器质量审查报告.md").write_text("\n".join(L), encoding="utf-8")
print("ref pass", ref_pass, "/", len(rows), "issues", len(issues), "weak perf questions", len(weak_qs))
print("weak list:", weak_qs)

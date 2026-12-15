# -*- coding: utf-8 -*-
"""
题库构建与自检脚本：
1. 汇总 problems_alg / problems_bug / problems_eng / problems_adv 四个模块里的 40 道题；
2. 校验字段、枚举、编号、标题长度、代码中不含 Markdown 围栏等格式约束；
3. 在独立子进程中验证：参考答案通过全部测试且压测 < 2 秒；缺陷代码至少让一组测试失败；
4. 通过后写出 dataset.json（UTF-8，顶层为数组），并用 json.loads 回读校验。

用法：python dataset_src/build_dataset.py
"""
import ast
import json
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))

import problems_alg, problems_bug, problems_eng, problems_adv  # noqa: E402

FIELDS = ["id", "category", "difficulty", "title", "entry_point", "prompt",
          "buggy_code", "reference_solution", "test_code"]
CATEGORIES = {"Algorithm", "BugFix", "Engineering", "Adversarial"}
DIFFICULTIES = {"Hard", "Extreme"}
EXPECTED_IDS = [f"{p}_{i:02d}" for p in ("ALG", "BUG", "ENG", "ADV") for i in range(1, 11)]
PERF_LIMIT_S = 2.0

RUNNER_TAIL = r'''
import sys, time, traceback
_mode = sys.argv[1]
_t0 = time.perf_counter()
try:
    if _mode == "ref":
        run_basic_tests(ENTRY)
        run_edge_tests(ENTRY)
        _t1 = time.perf_counter()
        run_perf_test(ENTRY)
        print("PERF_SECONDS=%.4f" % (time.perf_counter() - _t1))
    elif _mode == "bug_basic":
        run_basic_tests(ENTRY)
    elif _mode == "bug_edge":
        run_edge_tests(ENTRY)
    print("OK")
except BaseException:
    traceback.print_exc()
    sys.exit(3)
'''


def run_snippet(solution: str, test_code: str, entry: str, mode: str, timeout: float = 60):
    src = solution + "\n\n" + test_code + "\n\nENTRY = " + entry + "\n" + RUNNER_TAIL
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "case.py"
        f.write_text(src, encoding="utf-8")
        try:
            p = subprocess.run([sys.executable, str(f), mode], capture_output=True, text=True,
                               encoding="utf-8", timeout=timeout, cwd=d)
        except subprocess.TimeoutExpired:
            return False, "超时", None
    perf = None
    m = re.search(r"PERF_SECONDS=([0-9.]+)", p.stdout)
    if m:
        perf = float(m.group(1))
    ok = p.returncode == 0 and "OK" in p.stdout
    return ok, (p.stderr or p.stdout)[-800:], perf


def check_format(p: dict) -> list[str]:
    errs = []
    if list(p.keys()) != FIELDS:
        # 按规范顺序重排，缺字段才报错
        missing = [k for k in FIELDS if k not in p]
        extra = [k for k in p if k not in FIELDS]
        if missing or extra:
            errs.append(f"字段不符 缺少={missing} 多余={extra}")
    pid = p.get("id")
    if p.get("category") not in CATEGORIES:
        errs.append("category 非法")
    if p.get("difficulty") not in DIFFICULTIES:
        errs.append("difficulty 非法")
    if not (0 < len(p.get("title", "")) <= 15):
        errs.append(f"title 长度需 1~15 字：{len(p.get('title', ''))}")
    prefix = {"Algorithm": "ALG", "BugFix": "BUG", "Engineering": "ENG", "Adversarial": "ADV"}.get(p.get("category"))
    if prefix and not str(pid).startswith(prefix + "_"):
        errs.append("id 前缀与 category 不匹配")
    for k in ("buggy_code", "reference_solution", "test_code"):
        if "```" in p.get(k, ""):
            errs.append(f"{k} 含 Markdown 围栏")
    if (p["category"] == "BugFix") != bool(p["buggy_code"].strip()):
        errs.append("buggy_code 仅 BugFix 题填写")
    if p["entry_point"] not in re.findall(r"def\s+(\w+)\s*\(", p["reference_solution"]):
        errs.append("参考答案中没有 entry_point 函数")
    if f"def {p['entry_point']}(" not in p["prompt"]:
        errs.append("prompt 中缺少完整函数签名")
    if p["category"] == "BugFix" and f"def {p['entry_point']}(" not in p["buggy_code"]:
        errs.append("buggy_code 中没有 entry_point 函数")
    for fn in ("run_basic_tests", "run_edge_tests", "run_perf_test"):
        if f"def {fn}(func)" not in p["test_code"]:
            errs.append(f"test_code 缺少 {fn}(func)")
    for k in ("reference_solution", "buggy_code", "test_code"):
        if p[k].strip():
            try:
                ast.parse(p[k])
            except SyntaxError as e:
                errs.append(f"{k} 语法错误：{e}")
    return errs


def main() -> int:
    raw = (problems_alg.PROBLEMS + problems_bug.PROBLEMS
           + problems_eng.PROBLEMS + problems_adv.PROBLEMS)
    problems = [{k: p[k] for k in FIELDS if k in p} | {k: p[k] for k in p if k not in FIELDS} for p in raw]
    problems.sort(key=lambda p: EXPECTED_IDS.index(p["id"]) if p["id"] in EXPECTED_IDS else 999)
    failures = 0
    ids = [p["id"] for p in problems]
    if len(ids) != 40:
        print("题量不符合预期（应为 40 题）：", len(ids))
        failures += 1
    if ids != EXPECTED_IDS:
        print("编号不符合预期：", ids)
        failures += 1
    for cat in sorted(CATEGORIES):
        subset = [p for p in problems if p.get("category") == cat]
        hard = sum(1 for p in subset if p.get("difficulty") == "Hard")
        extreme = sum(1 for p in subset if p.get("difficulty") == "Extreme")
        if len(subset) != 10 or hard != 4 or extreme != 6:
            print(f"分类难度分布不符合 4 Hard + 6 Extreme：{cat} 共{len(subset)} Hard={hard} Extreme={extreme}")
            failures += 1

    print(f"{'编号':<8}{'难度':<8}{'参考答案':<8}{'压测(秒)':<10}{'缺陷代码被识破':<14}")
    for p in problems:
        errs = check_format(p)
        ok, msg, perf = run_snippet(p["reference_solution"], p["test_code"], p["entry_point"], "ref")
        status_ref = "通过" if ok else "失败"
        if not ok:
            errs.append("参考答案未通过测试：\n" + msg)
        elif perf is not None and perf >= PERF_LIMIT_S:
            errs.append(f"压测耗时 {perf:.2f}s >= {PERF_LIMIT_S}s")
        bug_state = "-"
        if p["buggy_code"].strip():
            caught = []
            for mode in ("bug_basic", "bug_edge"):
                b_ok, _, _ = run_snippet(p["buggy_code"], p["test_code"], p["entry_point"], mode)
                caught.append(not b_ok)
            bug_state = "基础=%s 边界=%s" % ("是" if caught[0] else "否", "是" if caught[1] else "否")
            if not any(caught):
                errs.append("缺陷代码没有被任何测试识破")
        print(f"{p['id']:<8}{p['difficulty']:<8}{status_ref:<8}{(f'{perf:.3f}' if perf is not None else '-'):<10}{bug_state}")
        for e in errs:
            failures += 1
            print("   [问题]", e)

    if failures:
        print(f"\n共 {failures} 个问题，未写出 dataset.json")
        return 1

    out = ROOT / "dataset.json"
    out.write_text(json.dumps(problems, ensure_ascii=False, indent=2), encoding="utf-8")
    back = json.loads(out.read_text(encoding="utf-8"))
    assert len(back) == 40 and all(list(x.keys()) == FIELDS for x in back)
    print(f"\n已写出 {out}（{len(back)} 题），json.loads 回读校验通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())

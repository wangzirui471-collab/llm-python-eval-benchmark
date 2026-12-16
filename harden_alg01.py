# -*- coding: utf-8 -*-
"""ALG_01 性能测试加固验证（不修改原始 dataset.json 主评测口径）：
原始 run_perf_test 仅断言返回值为正整数，未校验 40000 题随机实例的精确最优值。
本脚本构造 hardened test_code，对 8 个模型真实作答重新离线判分并比较；
同时构造一个“大输入作弊解”证明原测试漏洞真实存在。
"""
from __future__ import annotations
import json, os, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)
sys.path.insert(0, str(ROOT))
from eval_scorer import score_single_file

dataset = json.loads(Path("dataset.json").read_text(encoding="utf-8"))
q = next(x for x in dataset if x["id"] == "ALG_01")
orig = q["test_code"]
# 参考解在确定性种子 202601 的 40000/10000 规模上的精确最优值
hardened = orig.replace(
    "    assert isinstance(ans, int) and ans > 0\n",
    "    assert ans == 3505348, f'大规模精确值不符: {ans}'\n",
).replace(
    "    assert isinstance(ans2, int) and ans2 >= 0\n",
    "    assert ans2 == 1630869, f'内存规模精确值不符: {ans2}'\n",
)
assert hardened != orig and "3505348" in hardened and "1630869" in hardened
Path("reports/data/alg01_hardened_test_code.py").write_text(
    "# ALG_01 加固版 run_perf_test 精确断言（仅用于对比验证，不替代主结果原测试口径）\n" + hardened,
    encoding="utf-8",
)

MODELS = [
    ("gpt_6_3_astra_max", "GPT-6.3 Astra"),
    ("gemini_4_neon_xhigh", "Gemini 4 Neon"),
    ("minimax_m4_max", "MiniMax-M4"),
    ("kimi_k3_1_pro", "Kimi K3.1 Pro"),
    ("hunyuan_4", "Hunyuan 4"),
    ("deepseek_v4_1_flash_1214_max", "DeepSeek-V4.1-Flash"),
    ("glm_5_4", "GLM-5.4"),
    ("step_5_max", "Step-5"),
]
rows = []
for mid, disp in MODELS:
    p = Path("outputs") / mid / "ALG_01.py"
    with tempfile.TemporaryDirectory() as td:
        pass
    old_res = score_single_file(p, orig, q["entry_point"])
    new_res = score_single_file(p, hardened, q["entry_point"])
    rows.append({
        "id": mid, "display": disp,
        "old_passed": old_res["passed"], "old_perf_ok": old_res["perf_ok"],
        "old_error": old_res.get("error_detail"),
        "new_passed": new_res["passed"], "new_perf_ok": new_res["perf_ok"],
        "new_error": new_res.get("error_detail"),
        "old_perf_time_s": old_res.get("perf_time_s"), "new_perf_time_s": new_res.get("perf_time_s"),
    })
    print(disp, "old", old_res["passed"], "new", new_res["passed"], new_res.get("error_detail"))

# 漏洞演示：小输入调用参考解，大输入直接返回 1（原测试会全部通过）
ref = q["reference_solution"]
# 提取参考函数名与定义，包裹为 wrapper
cheat_code = ref + """

_orig_schedule_cooling_jobs = schedule_cooling_jobs

def schedule_cooling_jobs(jobs):
    if len(jobs) > 100:
        return 1
    return _orig_schedule_cooling_jobs(jobs)
"""
with tempfile.TemporaryDirectory() as td:
    cp = Path(td) / "ALG_01.py"
    cp.write_text(cheat_code, encoding="utf-8")
    cheat_old = score_single_file(cp, orig, q["entry_point"])
    cheat_new = score_single_file(cp, hardened, q["entry_point"])
print("cheat old:", cheat_old["passed"], cheat_old.get("error_detail"))
print("cheat new:", cheat_new["passed"], cheat_new.get("error_detail"))

out = {
    "question": "ALG_01",
    "orig_perf_assertion_problem": "原测试断言 isinstance(ans,int) and ans>0 / ans2>=0，不检查数值正确性",
    "hardened_expected": {"n_40000": 3505348, "n_10000": 1630869},
    "rows": rows,
    "changed_count": sum(1 for r in rows if r["old_passed"] != r["new_passed"]),
    "cheat_demo": {
        "description": "对 len(jobs)>100 直接返回 1，小规模调用参考解；用于验证原性能测试能否拦截“大输入返回常数”的作弊实现",
        "old_passed": cheat_old["passed"], "old_detail": cheat_old.get("error_detail"),
        "new_passed": cheat_new["passed"], "new_detail": cheat_new.get("error_detail"),
    },
}
Path("reports/data/alg01_hardened_comparison.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
print("written reports/data/alg01_hardened_comparison.json; changed", out["changed_count"])

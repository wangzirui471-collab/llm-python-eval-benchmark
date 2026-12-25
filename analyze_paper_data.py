# -*- coding: utf-8 -*-
"""
汇总论文所需的真实实验数据：
1) 读取 outputs/eval_summary.json 与 model_times.json；
2) 基于 8 个模型各 40 份真实作答 .py 运行 Pylint / Mypy / Bandit 补充工程指标；
3) 计算六维能力分数、加权综合得分并写入 paper_figures/paper_metrics.json。
"""
from __future__ import annotations

import glob
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT_DIR = ROOT / "paper_figures"
OUT_DIR.mkdir(exist_ok=True)
CACHE = OUT_DIR / "static_tools_cache.json"

MODEL_ORDER = [
    "gpt_6_3_astra_max",
    "gemini_helium_xhigh",
    "gemini_4_neon_xhigh",
    "kimi_k3_2_flash",
    "minimax_m4_max",
    "deepseek_v4_1_flash_1214_max",
    "hunyuan_4",
    "kimi_k3_1_pro",
    "hy4_1_flash",
    "glm_5_4",
    "step_5_max",
]

VERSION_IDS = {
    "gpt_6_3_astra_max": {"display": "GPT-6.3 Astra", "version": "gpt-6.3-astra", "mode": "接口调用", "mode_code": "api", "effort": "最高推理档", "is_new": False},
    "gemini_helium_xhigh": {"display": "gemini helium", "version": "gemini-helium-xhigh", "mode": "命令行工具调用", "mode_code": "cli", "effort": "极高推理档（40 题独立会话）", "is_new": True},
    "gemini_4_neon_xhigh": {"display": "Gemini 4 Neon", "version": "gemini-4-neon", "mode": "命令行工具调用", "mode_code": "cli", "effort": "命令行默认高推理档", "is_new": False},
    "kimi_k3_2_flash": {"display": "kimi-K3.2 flash", "version": "kimi-k3.2-flash", "mode": "接口调用", "mode_code": "api", "effort": "单会话连续作答", "is_new": True},
    "minimax_m4_max": {"display": "MiniMax-M4", "version": "MiniMax-M4", "mode": "接口调用", "mode_code": "api", "effort": "极致思考", "is_new": False},
    "deepseek_v4_1_flash_1214_max": {"display": "DeepSeek-V4.1-Flash", "version": "deepseek-v4.1-flash", "mode": "接口调用", "mode_code": "api", "effort": "深度思考模式", "is_new": False},
    "hunyuan_4": {"display": "Hunyuan 4", "version": "hunyuan_4", "mode": "接口调用", "mode_code": "api", "effort": "深度思考模式", "is_new": False},
    "kimi_k3_1_pro": {"display": "Kimi K3.1 Pro", "version": "kimi_k3_1_pro", "mode": "接口调用", "mode_code": "api", "effort": "极致思考", "is_new": False},
    "hy4_1_flash": {"display": "hy4.1 flash", "version": "hy4.1-flash", "mode": "接口调用", "mode_code": "api", "effort": "分批连续作答", "is_new": True},
    "glm_5_4": {"display": "GLM-5.4", "version": "glm_5_4", "mode": "接口调用", "mode_code": "api", "effort": "极致思考", "is_new": False},
    "step_5_max": {"display": "Step-5", "version": "step_5_max", "mode": "接口调用", "mode_code": "api", "effort": "极致思考", "is_new": False},
}


def run_tool(cmd: list[str], timeout: int = 300) -> subprocess.CompletedProcess:
    return subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        cwd=str(ROOT),
    )


def compute_static_tools() -> dict:
    if CACHE.is_file():
        try:
            return json.loads(CACHE.read_text(encoding="utf-8"))
        except Exception:
            pass
    result: dict = {}
    for mid in MODEL_ORDER:
        mdir = ROOT / "outputs" / mid
        files = sorted(str(p) for p in mdir.glob("*.py"))
        n = max(1, len(files))
        # Pylint：默认规则全部消息（convention/refactor/warning/error）
        p = run_tool([sys.executable, "-m", "pylint", "--output-format=json", "--score=n", "--reports=n", *files])
        try:
            pylint_msgs = json.loads(p.stdout or "[]")
        except Exception:
            pylint_msgs = []
        pylint_count = len(pylint_msgs)
        # Pylint 错误+警告（不含风格约定/重构建议），作为更严格的缺陷指标
        pylint_we = sum(1 for m in pylint_msgs if m.get("type") in ("error", "warning", "fatal"))

        # Mypy：默认类型检查（忽略第三方缺失导入）
        p = run_tool(
            [sys.executable, "-m", "mypy", "--ignore-missing-imports", "--no-error-summary", "--show-error-codes", "--no-color-output", *files],
            timeout=420,
        )
        mypy_errors = sum(1 for ln in (p.stdout or "").splitlines() if ": error:" in ln)

        # Bandit：默认安全规则
        p = run_tool([sys.executable, "-m", "bandit", "-f", "json", "-q", *files])
        try:
            b = json.loads(p.stdout or "{}")
            bandit_issues = len(b.get("results", []))
        except Exception:
            bandit_issues = -1

        result[mid] = {
            "files": len(files),
            "pylint_total_per_file": round(pylint_count / n, 2),
            "pylint_warn_err_per_file": round(pylint_we / n, 2),
            "mypy_errors_per_file": round(mypy_errors / n, 2),
            "bandit_issues_per_file": round(bandit_issues / n, 2),
            "bandit_issues_total": bandit_issues,
        }
        print(f"  static {mid}: pylint {result[mid]['pylint_total_per_file']}/file, mypy {result[mid]['mypy_errors_per_file']}/file, bandit {result[mid]['bandit_issues_per_file']}/file")
    CACHE.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result


def main() -> None:
    summary = json.loads((ROOT / "outputs" / "eval_summary.json").read_text(encoding="utf-8"))
    raw_models = {m["id"]: m for m in summary["models"]}
    assert set(raw_models) == set(MODEL_ORDER), f"模型列表与预期不一致: {sorted(raw_models)}"
    static = compute_static_tools()

    # 六维百分制口径（严格按要求：中间量 R、E 不四舍五入，仅最终 S 保留 2 位小数）：
    # D1~D4 = 算法/缺陷修复/工程实践/对抗专题的类别 Pass@1（%）
    # D5 = 稳健性 R = 边界通过率与性能达标率的算术平均（原始浮点）
    # D6 = 整轮端到端吞吐效率 E = 最短平均单题用时 / 本模型平均单题用时 × 100（原始浮点）
    #      T_i 取 total_time_s / 40 的未舍入浮点值
    raw_T = {mid: float(raw_models[mid]["total_time_s"]) / 40.0 for mid in MODEL_ORDER}
    min_avg_t = min(raw_T.values())
    models = []
    for mid in MODEL_ORDER:
        m = raw_models[mid]
        bc = m["by_category"]
        avg_t = raw_T[mid]
        raw_dims = {
            "algorithm": float(bc["Algorithm"]),
            "bugfix": float(bc["BugFix"]),
            "engineering": float(bc["Engineering"]),
            "adversarial": float(bc["Adversarial"]),
            "robust": 0.5 * float(m["edge_rate"]) + 0.5 * float(m["perf_rate"]),
            "speed": min_avg_t / avg_t * 100.0,
        }
        # 权重：四类题型各 0.20，稳健性 0.12，整轮端到端吞吐效率 0.08，合计 1.00
        composite_raw = (
            0.20 * raw_dims["algorithm"]
            + 0.20 * raw_dims["bugfix"]
            + 0.20 * raw_dims["engineering"]
            + 0.20 * raw_dims["adversarial"]
            + 0.12 * raw_dims["robust"]
            + 0.08 * raw_dims["speed"]
        )
        composite = round(composite_raw, 2)
        dims = {k: round(v, 4) for k, v in raw_dims.items()}
        err = m["error_counts"]
        models.append({
            "id": mid,
            **VERSION_IDS[mid],
            "effort_raw": m.get("effort"),
            "total": m["total"],
            "passed": m["passed"],
            "pass_rate": m["pass_rate"],
            "syntax_rate": m["syntax_rate"],
            "basic_rate": m["basic_rate"],
            "edge_rate": m["edge_rate"],
            "perf_rate": m["perf_rate"],
            "by_category": bc,
            "by_difficulty": m["by_difficulty"],
            "error_counts": err,
            "total_failures": m["total"] - m["passed"],
            "avg_latency_s": m.get("avg_latency_s"),
            "avg_completion_tokens": m.get("avg_completion_tokens"),
            "total_time_s": m.get("total_time_s"),
            "total_time_label": m.get("total_time_label"),
            "avg_time_per_q_s": m.get("avg_time_per_q_s"),
            "t_raw_s": round(avg_t, 6),
            "style_stats": m.get("style_stats"),
            "dims": dims,
            "dims_raw": raw_dims,
            "composite_raw": round(composite_raw, 6),
            "composite": composite,
            "static": static[mid],
        })
    models.sort(key=lambda x: (-x["pass_rate"], -x["composite"], x["id"]))

    out = {
        "generated_at": summary["generated_at"],
        "snapshot": "2026 年 12 月",
        "total_questions": summary["total_questions"],
        "categories": summary["categories"],
        "difficulties": summary["difficulties"],
        "min_avg_time_s": min_avg_t,
        "weights": {"algorithm": 0.20, "bugfix": 0.20, "engineering": 0.20, "adversarial": 0.20, "robust": 0.12, "speed": 0.08},
        "models": models,
    }
    (OUT_DIR / "paper_metrics.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print("已写入 paper_figures/paper_metrics.json")
    for m in models:
        print(f"  {m['display']:<26} pass {m['pass_rate']:>5.1f}%  composite {m['composite']:>6.2f}  dims {m['dims']}")


if __name__ == "__main__":
    main()

#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
大语言模型编程能力自动化判分与多维统计模块

功能：
- 读取 dataset.json、config.yaml 以及 outputs/<模型>/ 下的生成代码与 meta.json；
- 对每个已生成的 .py 文件，在独立临时目录中通过 python -I 子进程分别执行：
    1) 语法检查（ast.parse）
    2) run_basic_tests(entry_point)
    3) run_edge_tests(entry_point)
    4) run_perf_test(entry_point)（性能最多 3 次、至少 2 次通过）
  安全边界说明：这是“独立临时目录 + 子进程 + 最小环境变量 + 超时”的进程级隔离，
  不是 Docker/容器级安全沙箱（未限制网络、文件系统权限与 CPU/内存硬配额）。
- 按模型、按题目类别、按难度等级汇总多维指标与错误类型归因；
- 将汇总结果原子写入 outputs/eval_summary.json，供前端论文展示页面直接读取。

也可单独在命令行运行：
    python eval_scorer.py
"""

from __future__ import annotations

import ast
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path
from typing import Any

import yaml

# 子进程单题测试器：隔离执行基础、边界、性能三阶段并输出 JSON 报告
_CHILD_RUNNER = r'''
import json, sys, time, traceback, tracemalloc

sol_path, test_path, entry_name = sys.argv[1], sys.argv[2], sys.argv[3]
report = {
    "import_ok": False,
    "basic_ok": False,
    "edge_ok": False,
    "perf_ok": False,
    "perf_time_s": None,
    "peak_mem_mb": None,
    "error_type": None,
    "error_detail": "",
}

def _short_err(exc):
    return f"{type(exc).__name__}: {exc}"

sol_ns = {}
try:
    with open(sol_path, "r", encoding="utf-8") as f:
        sol_src = f.read()
    exec(compile(sol_src, sol_path, "exec"), sol_ns)
    if entry_name not in sol_ns or not callable(sol_ns[entry_name]):
        raise AttributeError(f"缺少入口函数 {entry_name}")
    func = sol_ns[entry_name]
    report["import_ok"] = True
except BaseException as e:
    report["error_type"] = "syntax_or_import" if isinstance(e, SyntaxError) else "runtime_error"
    report["error_detail"] = _short_err(e)
    print("__EVAL_JSON__" + json.dumps(report, ensure_ascii=True))
    sys.exit(0)

test_ns = {}
with open(test_path, "r", encoding="utf-8") as f:
    exec(compile(f.read(), test_path, "exec"), test_ns)

# 1. 基础测试
try:
    test_ns["run_basic_tests"](func)
    report["basic_ok"] = True
except AssertionError as e:
    report["error_type"] = "assertion_failed"
    report["error_detail"] = "基础用例未通过: " + (_short_err(e) if str(e) else "结果与预期不一致")
except BaseException as e:
    report["error_type"] = "runtime_error"
    report["error_detail"] = "基础用例运行异常: " + _short_err(e)

# 2. 边界测试
try:
    test_ns["run_edge_tests"](func)
    report["edge_ok"] = True
except AssertionError as e:
    if report["error_type"] is None:
        report["error_type"] = "edge_failed"
        report["error_detail"] = "边界用例未通过: " + (_short_err(e) if str(e) else "边界条件处理有误")
except BaseException as e:
    if report["error_type"] is None:
        report["error_type"] = "runtime_error"
        report["error_detail"] = "边界用例运行异常: " + _short_err(e)

# 3. 性能测试：最多运行 3 次，至少 2 次通过才判达标（消除单次系统抖动导致的误判）
def _run_one_perf():
    t0 = time.perf_counter()
    try:
        test_ns["run_perf_test"](func)
    except AssertionError as e:
        return False, "perf_failed", "性能红线未达标: " + _short_err(e), round(time.perf_counter() - t0, 4)
    except BaseException as e:
        return False, "runtime_error", "性能测试异常: " + _short_err(e), round(time.perf_counter() - t0, 4)
    elapsed = time.perf_counter() - t0
    if elapsed <= 2.0:
        return True, None, "", round(elapsed, 4)
    return False, "perf_failed", f"性能测试耗时 {elapsed:.2f} 秒，超过 2 秒上限", round(elapsed, 4)

_votes = 0
_runs = 0
_times = []
_last_fail = None
while _runs < 3:
    _runs += 1
    _ok, _et, _detail, _elapsed = _run_one_perf()
    _times.append(_elapsed)
    if _ok:
        _votes += 1
    else:
        _last_fail = (_et, _detail)
    if _votes >= 2 or (_runs - _votes) >= 2:
        break
    if (not _ok) and _elapsed > 2.5:
        # 单次耗时已远超红线，无需重复以防子进程超时
        break
report["perf_time_s"] = min(_times) if _times else None
if _votes >= 2:
    report["perf_ok"] = True
elif _last_fail is not None and report["error_type"] is None:
    report["error_type"], report["error_detail"] = _last_fail

print("__EVAL_JSON__" + json.dumps(report, ensure_ascii=False))
'''

MODEL_DISPLAY_NAMES = {
    "gpt_6_3_astra_max": "GPT-6.3 Astra（最高推理）",
    "gpt_6_3_max": "GPT-6.3 Max",
    "gemini_helium_xhigh": "gemini helium（命令行极高推理）",
    "gemini_4_neon_xhigh": "Gemini 4 Neon（极高推理）",
    "gemini_neon": "Gemini Neon",
    "kimi_k3_2_flash": "kimi-K3.2 flash（接口调用）",
    "minimax_m4_max": "MiniMax-M4（极致思考）",
    "minimax_m4": "MiniMax-M4",
    "deepseek_v4_1_flash_1214_max": "DeepSeek-V4.1-Flash（最高推理）",
    "deepseek_v4_1_flash": "DeepSeek-V4.1-Flash",
    "hunyuan_4": "Hunyuan 4（极致思考）",
    "kimi_k3_1_pro": "Kimi K3.1 Pro（极致思考）",
    "glm_5_4": "GLM-5.4（极致思考）",
    "step_5_max": "Step-5（极致思考）",
    "hy4_1_flash": "hy4.1 flash（接口调用）",
}

# 本批实测已作答模型对应各自的推理上限或实验档位
MODEL_EFFORT_LABELS = {
    "minimax_m4_max": "极致思考",
    "hunyuan_4": "极致思考",
    "kimi_k3_1_pro": "极致思考",
    "glm_5_4": "极致思考",
    "step_5_max": "极致思考",
    "gemini_helium_xhigh": "极高推理（40 题独立会话）",
    "kimi_k3_2_flash": "单会话连续作答",
    "hy4_1_flash": "分批连续作答",
}


def safe_name(s: str) -> str:
    return re.sub(r'[\\/:*?"<>|\s]+', "_", str(s)).strip("._") or "unnamed"


_TECH_PATTERNS = [
    ("堆/优先队列", re.compile(r"heapq\.|heappush|heappop")),
    ("双端队列", re.compile(r"deque\(")),
    ("二分查找", re.compile(r"bisect_(?:left|right)|insort")),
    ("正则解析", re.compile(r"re\.(?:compile|match|search|fullmatch|findall|sub|split)")),
    ("二进制结构", re.compile(r"struct\.(?:pack|unpack|unpack_from|pack_into)|struct\.Struct")),
    ("缓存/记忆化", re.compile(r"lru_cache|@cache|functools\.cache")),
    ("并发/异步", re.compile(r"asyncio\.|threading\.|ThreadPoolExecutor")),
    ("弱引用", re.compile(r"weakref\.")),
    ("十进制精度", re.compile(r"Decimal\(")),
]


def _compute_style_stats(mdir: Path, questions: list[dict]) -> dict[str, Any] | None:
    """基于模型已生成的答案代码，统计答题风格与常用技巧画像。"""
    files: list[Path] = []
    for q in questions:
        p = mdir / f"{q.get('id', '')}.py"
        if p.is_file() and p.stat().st_size > 0:
            files.append(p)
    if not files:
        return None
    total_lines = nonempty_lines = comment_lines = 0
    total_defs = total_classes = 0
    tech_counts: dict[str, int] = {}
    for p in files:
        try:
            src = p.read_text(encoding="utf-8", errors="replace")
        except Exception:
            continue
        lines = src.splitlines()
        total_lines += len(lines)
        ne = [ln for ln in lines if ln.strip()]
        nonempty_lines += len(ne)
        comment_lines += sum(1 for ln in lines if ln.strip().startswith("#"))
        try:
            tree = ast.parse(src)
            total_defs += sum(1 for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)))
            total_classes += sum(1 for n in ast.walk(tree) if isinstance(n, ast.ClassDef))
        except SyntaxError:
            pass
        for name, pat in _TECH_PATTERNS:
            if pat.search(src):
                tech_counts[name] = tech_counts.get(name, 0) + 1
    n = len(files)
    sorted_tech = sorted(tech_counts.items(), key=lambda kv: (-kv[1], kv[0]))
    return {
        "files": n,
        "avg_lines": round(total_lines / n, 1),
        "avg_nonempty_lines": round(nonempty_lines / n, 1),
        "comment_ratio": round(comment_lines / max(1, nonempty_lines) * 100, 2),
        "avg_defs": round(total_defs / n, 2),
        "avg_classes": round(total_classes / n, 2),
        "tech_counts": dict(sorted_tech),
    }


def score_single_file(code_path: Path, test_code: str, entry_point: str, timeout_s: float = 8.0) -> dict[str, Any]:
    """在独立临时目录中通过 python -I 子进程执行单个模型输出文件的三阶段测试。
    注意：这是进程/目录级隔离而非完整安全沙箱（未限制网络、文件系统与 CPU/内存硬配额），
    论文与 README 中不得表述为“完整安全沙箱/Docker 沙箱”。"""
    src = code_path.read_text(encoding="utf-8", errors="replace")
    syntax_ok = False
    try:
        ast.parse(src)
        syntax_ok = True
    except SyntaxError as e:
        return {
            "syntax_ok": False,
            "basic_ok": False,
            "edge_ok": False,
            "perf_ok": False,
            "passed": False,
            "perf_time_s": None,
            "error_type": "syntax_error",
            "error_detail": f"语法错误（第 {e.lineno or '?'} 行）：{e.msg}",
        }

    with tempfile.TemporaryDirectory(prefix="eval_score_") as workdir:
        w = Path(workdir)
        sol_f = w / "solution.py"
        test_f = w / "test_case.py"
        run_f = w / "runner.py"
        sol_f.write_text(src, encoding="utf-8")
        test_f.write_text(test_code, encoding="utf-8")
        run_f.write_text(_CHILD_RUNNER, encoding="utf-8")

        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
        # 最小化继承环境变量，避免向被评测代码泄露父进程的密钥类环境变量
        safe_env = {
            "PATH": os.environ.get("PATH", ""),
            "SYSTEMROOT": os.environ.get("SYSTEMROOT", ""),
            "WINDIR": os.environ.get("WINDIR", ""),
            "TEMP": os.environ.get("TEMP", workdir),
            "TMP": os.environ.get("TMP", workdir),
            "PYTHONIOENCODING": "utf-8",
            "PYTHONDONTWRITEBYTECODE": "1",
        }
        try:
            proc = subprocess.run(
                [sys.executable, "-I", str(run_f), str(sol_f), str(test_f), entry_point],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout_s,
                cwd=workdir,
                env=safe_env,
                creationflags=flags,
            )
        except subprocess.TimeoutExpired:
            return {
                "syntax_ok": syntax_ok,
                "basic_ok": False,
                "edge_ok": False,
                "perf_ok": False,
                "passed": False,
                "perf_time_s": round(timeout_s, 3),
                "error_type": "timeout",
                "error_detail": f"执行超过 {timeout_s:.0f} 秒被强制终止（可能死循环或算法复杂度过高）",
            }

        raw_out = proc.stdout or ""
        marker = "__EVAL_JSON__"
        idx = raw_out.rfind(marker)
        if idx == -1:
            err_tail = (proc.stderr or raw_out).strip()[-300:]
            return {
                "syntax_ok": syntax_ok,
                "basic_ok": False,
                "edge_ok": False,
                "perf_ok": False,
                "passed": False,
                "perf_time_s": None,
                "error_type": "runtime_error",
                "error_detail": err_tail or f"子进程异常退出（退出码 {proc.returncode}）",
            }
        try:
            rep = json.loads(raw_out[idx + len(marker):].splitlines()[0])
        except json.JSONDecodeError:
            return {
                "syntax_ok": syntax_ok,
                "basic_ok": False,
                "edge_ok": False,
                "perf_ok": False,
                "passed": False,
                "perf_time_s": None,
                "error_type": "runtime_error",
                "error_detail": "测试结果解析失败",
            }

        passed = bool(rep["basic_ok"] and rep["edge_ok"] and rep["perf_ok"])
        return {
            "syntax_ok": syntax_ok,
            "basic_ok": bool(rep["basic_ok"]),
            "edge_ok": bool(rep["edge_ok"]),
            "perf_ok": bool(rep["perf_ok"]),
            "passed": passed,
            "perf_time_s": rep.get("perf_time_s"),
            "error_type": None if passed else (rep.get("error_type") or "assertion_failed"),
            "error_detail": "" if passed else (rep.get("error_detail") or "未通过全部测试用例"),
        }


def _rate(num: int, den: int) -> float:
    return round((num / den) * 100.0, 1) if den > 0 else 0.0


def evaluate_workspace(root: Path) -> dict[str, Any]:
    """扫描整个项目目录并完成全部已生成代码的评测与多维聚合。"""
    cfg_path = root / "config.yaml"
    cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) if cfg_path.is_file() else {}
    dataset_path = root / cfg.get("dataset", "dataset.json")
    out_root = root / cfg.get("output_dir", "outputs")

    questions_raw: list[dict] = []
    if dataset_path.is_file():
        questions_raw = json.loads(dataset_path.read_text(encoding="utf-8-sig"))

    # 读取模型总用时口径（人工/批量整轮作答总时长，秒）
    model_times: dict[str, dict[str, Any]] = {}
    times_path = root / "model_times.json"
    if times_path.is_file():
        try:
            loaded_times = json.loads(times_path.read_text(encoding="utf-8-sig"))
            if isinstance(loaded_times, dict):
                model_times = loaded_times
        except Exception:
            model_times = {}

    # 调用方式分类（统一口径）：除 Gemini 4 Neon 为本地 CLI 外，其余 7 个模型均为 API 调用。
    # 采集渠道与留证：仅 GPT-6.3 Astra 与 DeepSeek-V4.1-Flash 留存逐题 meta 与 raw；
    # 其余模型仅有 40 份 .py 与整轮用时注记（详见 reports/02）。
    acq_status = cfg.get("acquisition_status") if isinstance(cfg.get("acquisition_status"), dict) else {}

    def _acq_fields(name: str) -> dict[str, Any]:
        rec = acq_status.get(name) if isinstance(acq_status.get(name), dict) else {}
        path = rec.get("acquisition_path") or "unknown"
        full = bool(rec.get("per_question_meta")) and bool(rec.get("raw_responses"))
        default_mode = "cli" if name in ("gemini_4_neon_xhigh", "gemini_helium_xhigh") else "api"
        return {
            "access_mode": rec.get("access_mode") or default_mode,
            "acquisition_path": path,
            "acquisition_evidence_level": "per_question_meta_and_raw" if full else ("note_only" if rec.get("evidence") else "unknown"),
        }

    model_entries: list[dict[str, Any]] = []
    seen_models: set[str] = set()
    for m in cfg.get("models", []):
        name = m.get("name")
        if name and name not in seen_models:
            seen_models.add(name)
            acq_f = _acq_fields(name)
            model_entries.append({
                "id": name,
                "label": MODEL_DISPLAY_NAMES.get(name, name),
                "mode": acq_f.get("access_mode") or m.get("type", "api"),
                "model_ref": m.get("model", ""),
                "effort": MODEL_EFFORT_LABELS.get(name) or m.get("reasoning_effort") or ("高（命令行默认）" if m.get("type") == "cli" else "标准"),
                **acq_f,
            })
    if out_root.is_dir():
        for child in sorted(out_root.iterdir()):
            if child.is_dir() and child.name not in seen_models and not child.name.startswith("."):
                seen_models.add(child.name)
                acq_f = _acq_fields(child.name)
                model_entries.append({
                    "id": child.name,
                    "label": MODEL_DISPLAY_NAMES.get(child.name, child.name),
                    "mode": acq_f.get("access_mode") or "api",
                    "model_ref": child.name,
                    "effort": MODEL_EFFORT_LABELS.get(child.name, "标准"),
                    **acq_f,
                })

    questions_summary = [
        {
            "id": q["id"],
            "title": q.get("title", q["id"]),
            "category": q.get("category", "Algorithm"),
            "difficulty": q.get("difficulty", "Hard"),
            "entry_point": q.get("entry_point", ""),
        }
        for q in questions_raw
    ]

    categories = []
    for q in questions_summary:
        if q["category"] not in categories:
            categories.append(q["category"])
    diff_order = ["Easy", "Medium", "Hard", "Extreme"]
    difficulties = [d for d in diff_order if any(q["difficulty"] == d for q in questions_summary)]

    models_report: list[dict[str, Any]] = []
    matrix: dict[str, dict[str, dict[str, Any]]] = {}  # qid -> model_id -> result
    for q in questions_summary:
        matrix[q["id"]] = {}

    total_generated_files = 0

    for m in model_entries:
        mid = m["id"]
        mdir = out_root / safe_name(mid)
        meta_file = mdir / "meta.json"
        meta: dict[str, dict] = {}
        if meta_file.is_file():
            try:
                meta = json.loads(meta_file.read_text(encoding="utf-8"))
            except Exception:
                meta = {}

        n_total = len(questions_raw)
        n_completed = 0
        n_passed = 0
        n_syntax = 0
        n_basic = 0
        n_edge = 0
        n_perf = 0
        latencies: list[float] = []
        prompt_tokens_list: list[int] = []
        comp_tokens_list: list[int] = []
        error_counts: dict[str, int] = {
            "syntax_error": 0,
            "assertion_failed": 0,
            "edge_failed": 0,
            "perf_failed": 0,
            "timeout": 0,
            "runtime_error": 0,
            "api_error": 0,
        }
        cat_stats = {c: {"passed": 0, "total": 0} for c in categories}
        diff_stats = {d: {"passed": 0, "total": 0} for d in difficulties}

        for q in questions_raw:
            qid = q["id"]
            cat = q.get("category", "Algorithm")
            diff = q.get("difficulty", "Hard")
            cat_stats[cat]["total"] += 1
            diff_stats[diff]["total"] += 1

            py_file = mdir / f"{qid}.py"
            qmeta = meta.get(qid, {})
            lat = qmeta.get("latency_s")
            if isinstance(lat, (int, float)):
                latencies.append(float(lat))
            if isinstance(qmeta.get("prompt_tokens"), int):
                prompt_tokens_list.append(qmeta["prompt_tokens"])
            if isinstance(qmeta.get("completion_tokens"), int):
                comp_tokens_list.append(qmeta["completion_tokens"])

            if py_file.is_file() and py_file.stat().st_size > 0:
                total_generated_files += 1
                n_completed += 1
                res = score_single_file(py_file, q.get("test_code", ""), q.get("entry_point", ""))
                if res["syntax_ok"]:
                    n_syntax += 1
                if res["basic_ok"]:
                    n_basic += 1
                if res["edge_ok"]:
                    n_edge += 1
                if res["perf_ok"]:
                    n_perf += 1
                if res["passed"]:
                    n_passed += 1
                    cat_stats[cat]["passed"] += 1
                    diff_stats[diff]["passed"] += 1
                    status = "pass"
                elif res["basic_ok"] or res["edge_ok"]:
                    status = "partial"
                else:
                    status = "fail"
                et = res.get("error_type")
                if et:
                    error_counts[et] = error_counts.get(et, 0) + 1
                matrix[qid][mid] = {
                    "status": status,
                    "syntax_ok": res["syntax_ok"],
                    "basic_ok": res["basic_ok"],
                    "edge_ok": res["edge_ok"],
                    "perf_ok": res["perf_ok"],
                    "latency_s": lat,
                    "perf_time_s": res["perf_time_s"],
                    "error_type": et,
                    "error_detail": res["error_detail"],
                }
            elif qmeta.get("status") == "error":
                error_counts["api_error"] += 1
                matrix[qid][mid] = {
                    "status": "fail",
                    "syntax_ok": False,
                    "basic_ok": False,
                    "edge_ok": False,
                    "perf_ok": False,
                    "latency_s": lat,
                    "perf_time_s": None,
                    "error_type": "api_error",
                    "error_detail": qmeta.get("error") or "调用失败",
                }
            else:
                matrix[qid][mid] = {
                    "status": "pending",
                    "syntax_ok": None,
                    "basic_ok": None,
                    "edge_ok": None,
                    "perf_ok": None,
                    "latency_s": None,
                    "perf_time_s": None,
                    "error_type": None,
                    "error_detail": "尚未运行该题",
                }

        timing = model_times.get(mid) if isinstance(model_times.get(mid), dict) else {}
        total_time_s = timing.get("total_time_s")
        if not isinstance(total_time_s, (int, float)):
            total_time_s = None
        total_time_label = timing.get("total_time_label")
        if not isinstance(total_time_label, str) or not total_time_label.strip():
            if total_time_s is not None:
                sec = int(round(total_time_s))
                total_time_label = f"{sec // 60} 分 {sec % 60} 秒"
            else:
                total_time_label = None
        avg_time_per_q_s = None
        if total_time_s is not None and n_total > 0 and n_completed == n_total:
            avg_time_per_q_s = round(float(total_time_s) / n_total, 2)
        style_stats = _compute_style_stats(mdir, questions_raw)
        models_report.append({
            **m,
            "total": n_total,
            "completed": n_completed,
            "passed": n_passed,
            "pass_rate": _rate(n_passed, n_total),
            "syntax_rate": _rate(n_syntax, n_total),
            "basic_rate": _rate(n_basic, n_total),
            "edge_rate": _rate(n_edge, n_total),
            "perf_rate": _rate(n_perf, n_total),
            "avg_latency_s": round(sum(latencies) / len(latencies), 2) if latencies else None,
            "avg_time_per_q_s": avg_time_per_q_s,
            "avg_completion_tokens": round(sum(comp_tokens_list) / len(comp_tokens_list)) if comp_tokens_list else None,
            "total_time_s": round(float(total_time_s), 1) if total_time_s is not None else None,
            "total_time_label": total_time_label,
            "style_stats": style_stats,
            "by_category": {c: _rate(v["passed"], v["total"]) for c, v in cat_stats.items()},
            "by_difficulty": {d: _rate(v["passed"], v["total"]) for d, v in diff_stats.items()},
            "error_counts": error_counts,
        })

    summary = {
        "is_demo": False,
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "has_real_results": total_generated_files > 0,
        "total_questions": len(questions_summary),
        "categories": categories,
        "difficulties": difficulties,
        "models": models_report,
        "questions": questions_summary,
        "matrix": matrix,
    }

    out_root.mkdir(parents=True, exist_ok=True)
    tmp = out_root / "eval_summary.json.tmp"
    target = out_root / "eval_summary.json"
    tmp.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, target)
    return summary


if __name__ == "__main__":
    base = Path(__file__).resolve().parent
    t0 = time.perf_counter()
    res = evaluate_workspace(base)
    dt = time.perf_counter() - t0
    print(f"评测完成（耗时 {dt:.2f} 秒），题库共 {res['total_questions']} 题，结果已写入 outputs/eval_summary.json")
    for m in res["models"]:
        print(f"  - {m['label']}: 已完成 {m['completed']}/{m['total']}，通过率 {m['pass_rate']}%")

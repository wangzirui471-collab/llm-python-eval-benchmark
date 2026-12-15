#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
大语言模型编程能力多维评测 —— 本地论文展示前端服务（纯 Python 标准库）

用法：
    python web_server.py
    python web_server.py --port 8765
"""

from __future__ import annotations

import argparse
import json
import mimetypes
import random
import threading
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

import yaml

import eval_scorer

ROOT = Path(__file__).resolve().parent
WEB_DIR = ROOT / "web"
_RESCORE_LOCK = threading.Lock()


def _load_dataset() -> list[dict[str, Any]]:
    cfg_path = ROOT / "config.yaml"
    cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) if cfg_path.is_file() else {}
    ds_path = ROOT / cfg.get("dataset", "dataset.json")
    if not ds_path.is_file():
        return []
    return json.loads(ds_path.read_text(encoding="utf-8-sig"))


def _get_real_summary(force_eval: bool = False) -> dict[str, Any]:
    summary_path = ROOT / "outputs" / "eval_summary.json"
    if force_eval or not summary_path.is_file():
        with _RESCORE_LOCK:
            return eval_scorer.evaluate_workspace(ROOT)
    try:
        data = json.loads(summary_path.read_text(encoding="utf-8"))
        # 若 outputs 目录中出现了新文件但汇总里还是 0，则自动刷新一次
        if not data.get("has_real_results"):
            out_dir = ROOT / "outputs"
            if any(p.suffix == ".py" for p in out_dir.rglob("*.py")):
                with _RESCORE_LOCK:
                    return eval_scorer.evaluate_workspace(ROOT)
        return data
    except Exception:
        with _RESCORE_LOCK:
            return eval_scorer.evaluate_workspace(ROOT)


def _build_demo_summary() -> dict[str, Any]:
    """基于当前真实题库生成确定性演示样例数据，仅供论文版式与图表展示预览。"""
    questions_raw = _load_dataset()
    questions = [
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
    for q in questions:
        if q["category"] not in categories:
            categories.append(q["category"])
    diff_order = ["Easy", "Medium", "Hard", "Extreme"]
    difficulties = [d for d in diff_order if any(q["difficulty"] == d for q in questions)]

    # 四个代表性模型配置（确定性伪随机，保证每次打开一致）
    profiles = [
        {
            "id": "gpt_6_3_astra_max",
            "label": "GPT-6.3 Astra（最高推理）",
            "mode": "api",
            "effort": "最高推理",
            "cat_skill": {"Algorithm": 0.90, "BugFix": 0.92, "Engineering": 0.88, "Adversarial": 0.87},
            "diff_pen": {"Easy": 0.08, "Medium": 0.02, "Hard": -0.09, "Extreme": -0.22},
            "lat_base": 24.5,
            "tok_base": 1840,
        },
        {
            "id": "gemini_4_neon_xhigh",
            "label": "Gemini 4 Neon（极高推理）",
            "mode": "cli",
            "effort": "极高推理",
            "cat_skill": {"Algorithm": 0.92, "BugFix": 0.84, "Engineering": 0.86, "Adversarial": 0.83},
            "diff_pen": {"Easy": 0.08, "Medium": 0.03, "Hard": -0.08, "Extreme": -0.18},
            "lat_base": 19.2,
            "tok_base": 1620,
        },
        {
            "id": "deepseek_v4_1_flash_1214_max",
            "label": "DeepSeek-V4.1-Flash（最高推理）",
            "mode": "api",
            "effort": "最高推理",
            "cat_skill": {"Algorithm": 0.86, "BugFix": 0.80, "Engineering": 0.78, "Adversarial": 0.75},
            "diff_pen": {"Easy": 0.10, "Medium": 0.01, "Hard": -0.14, "Extreme": -0.28},
            "lat_base": 11.4,
            "tok_base": 1410,
        },
        {
            "id": "minimax_m4_max",
            "label": "MiniMax-M4（最高推理）",
            "mode": "api",
            "effort": "最高推理",
            "cat_skill": {"Algorithm": 0.74, "BugFix": 0.82, "Engineering": 0.80, "Adversarial": 0.77},
            "diff_pen": {"Easy": 0.12, "Medium": 0.00, "Hard": -0.18, "Extreme": -0.32},
            "lat_base": 14.8,
            "tok_base": 1530,
        },
    ]

    rng = random.Random(20261215)
    matrix: dict[str, dict[str, dict[str, Any]]] = {q["id"]: {} for q in questions}
    models_out: list[dict[str, Any]] = []

    err_messages = {
        "edge_failed": "边界用例断言未通过：空输入或极值条件未正确处理",
        "assertion_failed": "常规逻辑用例结果与预期偏差",
        "perf_failed": "大规模压力测试超时，疑似采用平方级暴力实现",
        "runtime_error": "运行期抛出类型或索引越界异常",
        "timeout": "单题执行超过 8 秒上限被终止",
    }

    for prof in profiles:
        mid = prof["id"]
        n_total = len(questions)
        n_passed = n_syntax = n_basic = n_edge = n_perf = 0
        lats: list[float] = []
        toks: list[int] = []
        err_counts = {
            "syntax_error": 0, "assertion_failed": 0, "edge_failed": 0,
            "perf_failed": 0, "timeout": 0, "runtime_error": 0, "api_error": 0,
        }
        cat_stats = {c: {"passed": 0, "total": 0} for c in categories}
        diff_stats = {d: {"passed": 0, "total": 0} for d in difficulties}

        for q in questions:
            qid = q["id"]
            cat = q["category"]
            diff = q["difficulty"]
            cat_stats[cat]["total"] += 1
            diff_stats[diff]["total"] += 1

            p = prof["cat_skill"].get(cat, 0.8) + prof["diff_pen"].get(diff, 0.0)
            p = max(0.18, min(0.98, p))
            r = rng.random()

            diff_mult = {"Easy": 0.65, "Medium": 1.0, "Hard": 1.45, "Extreme": 1.85}.get(diff, 1.0)
            lat = round(prof["lat_base"] * diff_mult * rng.uniform(0.75, 1.30), 2)
            lats.append(lat)
            if prof["mode"] == "api":
                toks.append(int(prof["tok_base"] * diff_mult * rng.uniform(0.8, 1.25)))

            if r < p:
                n_passed += 1
                n_syntax += 1
                n_basic += 1
                n_edge += 1
                n_perf += 1
                cat_stats[cat]["passed"] += 1
                diff_stats[diff]["passed"] += 1
                matrix[qid][mid] = {
                    "status": "pass",
                    "syntax_ok": True,
                    "basic_ok": True,
                    "edge_ok": True,
                    "perf_ok": True,
                    "latency_s": lat,
                    "perf_time_s": round(rng.uniform(0.03, 0.28), 3),
                    "error_type": None,
                    "error_detail": "",
                }
            else:
                n_syntax += 1
                # 区分部分通过与彻底未通过
                if rng.random() < 0.65:
                    basic_ok = True
                    n_basic += 1
                    et = rng.choice(["edge_failed", "perf_failed"])
                    edge_ok = (et != "edge_failed")
                    perf_ok = (et != "perf_failed")
                    if edge_ok:
                        n_edge += 1
                    if perf_ok:
                        n_perf += 1
                    status = "partial"
                else:
                    basic_ok = edge_ok = perf_ok = False
                    et = rng.choice(["assertion_failed", "runtime_error", "timeout"])
                    status = "fail"
                err_counts[et] += 1
                matrix[qid][mid] = {
                    "status": status,
                    "syntax_ok": True,
                    "basic_ok": basic_ok,
                    "edge_ok": edge_ok,
                    "perf_ok": perf_ok,
                    "latency_s": lat,
                    "perf_time_s": None if et in ("perf_failed", "timeout") else round(rng.uniform(0.05, 0.35), 3),
                    "error_type": et,
                    "error_detail": err_messages[et],
                }

        models_out.append({
            "id": mid,
            "label": prof["label"],
            "mode": prof["mode"],
            "effort": prof["effort"],
            "total": n_total,
            "completed": n_total,
            "passed": n_passed,
            "pass_rate": round(n_passed / n_total * 100, 1) if n_total else 0.0,
            "syntax_rate": round(n_syntax / n_total * 100, 1) if n_total else 0.0,
            "basic_rate": round(n_basic / n_total * 100, 1) if n_total else 0.0,
            "edge_rate": round(n_edge / n_total * 100, 1) if n_total else 0.0,
            "perf_rate": round(n_perf / n_total * 100, 1) if n_total else 0.0,
            "avg_latency_s": round(sum(lats) / len(lats), 2) if lats else None,
            "avg_completion_tokens": round(sum(toks) / len(toks)) if toks else None,
            "by_category": {c: round(v["passed"] / v["total"] * 100, 1) if v["total"] else 0.0 for c, v in cat_stats.items()},
            "by_difficulty": {d: round(v["passed"] / v["total"] * 100, 1) if v["total"] else 0.0 for d, v in diff_stats.items()},
            "error_counts": err_counts,
        })

    return {
        "is_demo": True,
        "generated_at": "演示样例（基于当前真实题库结构模拟）",
        "has_real_results": False,
        "total_questions": len(questions),
        "categories": categories,
        "difficulties": difficulties,
        "models": models_out,
        "questions": questions,
        "matrix": matrix,
    }


def _get_question_detail(qid: str, mode: str) -> dict[str, Any] | None:
    questions_raw = _load_dataset()
    q = next((x for x in questions_raw if x.get("id") == qid), None)
    if q is None:
        return None

    summary = _build_demo_summary() if mode == "demo" else _get_real_summary(False)
    q_matrix = summary.get("matrix", {}).get(qid, {})
    out_root = ROOT / "outputs"

    outputs_by_model: list[dict[str, Any]] = []
    for m in summary.get("models", []):
        mid = m["id"]
        cell = q_matrix.get(mid, {})
        code_text = ""
        reasoning_text = ""
        if mode == "demo":
            if cell.get("status") == "pass":
                code_text = "# [演示样例] 该模型在此题全部测试用例通过\n" + q.get("reference_solution", "")
            else:
                code_text = (
                    f"# [演示样例] 模拟未通过场景：{cell.get('error_detail', '')}\n"
                    f"# 切换为「真实评测数据」并运行评测脚本后，此处将显示该模型真实生成的代码。\n"
                    f"def {q.get('entry_point', 'solution')}(*args, **kwargs):\n"
                    f"    raise NotImplementedError('演示样例占位实现')\n"
                )
        else:
            mdir = out_root / eval_scorer.safe_name(mid)
            py_file = mdir / f"{qid}.py"
            rea_file = mdir / "raw" / f"{qid}.reasoning.txt"
            if py_file.is_file():
                code_text = py_file.read_text(encoding="utf-8", errors="replace")
            if rea_file.is_file():
                reasoning_text = rea_file.read_text(encoding="utf-8", errors="replace")[:12000]

        outputs_by_model.append({
            "model_id": mid,
            "model_label": m["label"],
            "result": cell,
            "code": code_text,
            "reasoning": reasoning_text,
        })

    return {
        "id": q["id"],
        "title": q.get("title", q["id"]),
        "category": q.get("category", ""),
        "difficulty": q.get("difficulty", ""),
        "entry_point": q.get("entry_point", ""),
        "prompt": q.get("prompt", ""),
        "buggy_code": q.get("buggy_code", ""),
        "reference_solution": q.get("reference_solution", ""),
        "test_code": q.get("test_code", ""),
        "is_demo": mode == "demo",
        "outputs": outputs_by_model,
    }


class DashboardHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args: Any) -> None:
        pass  # 保持控制台干净

    def _send_json(self, obj: Any, status: int = HTTPStatus.OK) -> None:
        raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def _send_file(self, path: Path) -> None:
        if not path.is_file():
            self.send_error(HTTPStatus.NOT_FOUND, "文件不存在")
            return
        ctype, _ = mimetypes.guess_type(str(path))
        if path.suffix == ".css":
            ctype = "text/css; charset=utf-8"
        elif path.suffix == ".js":
            ctype = "application/javascript; charset=utf-8"
        elif path.suffix == ".html":
            ctype = "text/html; charset=utf-8"
        elif ctype is None:
            ctype = "application/octet-stream"
        data = path.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = unquote(parsed.path)
        qs = parse_qs(parsed.query)

        if path == "/api/summary":
            mode = (qs.get("mode", ["auto"])[0] or "auto").lower()
            real = _get_real_summary(False)
            if mode == "real":
                self._send_json(real)
            elif mode == "demo":
                demo = _build_demo_summary()
                demo["has_real_results"] = real.get("has_real_results", False)
                self._send_json(demo)
            else:
                if real.get("has_real_results"):
                    self._send_json(real)
                else:
                    demo = _build_demo_summary()
                    demo["has_real_results"] = False
                    self._send_json(demo)
            return

        if path.startswith("/api/question/"):
            qid = path[len("/api/question/"):].strip("/")
            mode = (qs.get("mode", ["real"])[0] or "real").lower()
            detail = _get_question_detail(qid, mode)
            if detail is None:
                self._send_json({"error": "未找到该题目"}, HTTPStatus.NOT_FOUND)
            else:
                self._send_json(detail)
            return

        # 静态资源路由（防目录穿越）
        rel = "index.html" if path in ("/", "") else path.lstrip("/")
        candidate = (WEB_DIR / rel).resolve()
        if not str(candidate).startswith(str(WEB_DIR.resolve())):
            self.send_error(HTTPStatus.FORBIDDEN, "禁止访问")
            return
        self._send_file(candidate)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/api/rescore":
            summary = _get_real_summary(force_eval=True)
            self._send_json(summary)
            return
        self.send_error(HTTPStatus.NOT_FOUND, "未知接口")


def main() -> None:
    ap = argparse.ArgumentParser(description="主流大语言模型编程能力评测展示服务")
    ap.add_argument("--host", default="127.0.0.1", help="监听地址，默认仅本机")
    ap.add_argument("--port", type=int, default=8765, help="监听端口，默认 8765")
    ap.add_argument("--open", action="store_true", help="启动后自动打开默认浏览器")
    args = ap.parse_args()

    server = ThreadingHTTPServer((args.host, args.port), DashboardHandler)
    url = f"http://{args.host}:{args.port}"
    print(f"论文评测展示前端已启动：{url}")
    print("按 Ctrl+C 停止服务。")
    if args.open:
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n服务已停止。")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()

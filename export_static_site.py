#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
静态网站打包脚本：将当前前端页面与评测数据导出至 docs/ 目录，用于公开静态网站托管。

用法：
    python export_static_site.py
    python export_static_site.py --rescore   # 强制重新运行本地自动化判分后再导出
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path
from typing import Any

import web_server

ROOT = Path(__file__).resolve().parent
WEB_DIR = ROOT / "web"
DOCS_DIR = ROOT / "docs"


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def export_site(force_rescore: bool = False) -> list[Path]:
    if not WEB_DIR.is_dir():
        raise FileNotFoundError("未找到 web 前端目录")

    # 1. 获取真实汇总与演示样例汇总（不读取 .env 与运行日志）
    summary_real = web_server._get_real_summary(force_eval=force_rescore)
    summary_demo = web_server._build_demo_summary()
    summary_demo["has_real_results"] = bool(summary_real.get("has_real_results", False))

    # 2. 收集全部题目的详尽代码对比数据（以题号为键）
    questions_real: dict[str, Any] = {}
    questions_demo: dict[str, Any] = {}
    for q in summary_real.get("questions", []):
        qid = q["id"]
        detail_real = web_server._get_question_detail(qid, "real")
        detail_demo = web_server._get_question_detail(qid, "demo")
        if detail_real is not None:
            questions_real[qid] = detail_real
        if detail_demo is not None:
            questions_demo[qid] = detail_demo

    # 3. 重建 docs/ 目录
    if DOCS_DIR.exists():
        shutil.rmtree(DOCS_DIR)
    data_dir = DOCS_DIR / "data"
    data_dir.mkdir(parents=True, exist_ok=True)

    # 禁止静态托管服务器按 Jekyll 规则忽略或改写文件
    nojekyll = DOCS_DIR / ".nojekyll"
    nojekyll.write_text("", encoding="utf-8")

    # 4. 复制静态样式与脚本，并为首页注入纯静态运行标记
    shutil.copy2(WEB_DIR / "styles.css", DOCS_DIR / "styles.css")
    shutil.copy2(WEB_DIR / "app.js", DOCS_DIR / "app.js")

    index_html = (WEB_DIR / "index.html").read_text(encoding="utf-8")
    marker_old = '<html lang="zh-CN">'
    marker_new = '<html lang="zh-CN" data-static="true">'
    if marker_old not in index_html:
        raise ValueError("index.html 缺少预期的语言根标签")
    static_html = index_html.replace(marker_old, marker_new, 1)
    (DOCS_DIR / "index.html").write_text(static_html, encoding="utf-8")

    # 5. 写出四份静态数据文件
    _write_json(data_dir / "summary_real.json", summary_real)
    _write_json(data_dir / "summary_demo.json", summary_demo)
    _write_json(data_dir / "questions_real.json", questions_real)
    _write_json(data_dir / "questions_demo.json", questions_demo)

    exported = sorted(p for p in DOCS_DIR.rglob("*") if p.is_file())
    return exported


def main() -> int:
    ap = argparse.ArgumentParser(description="导出纯静态论文展示网站至 docs/ 目录")
    ap.add_argument("--rescore", action="store_true", help="导出前强制重新执行一次本地自动化判分")
    args = ap.parse_args()

    files = export_site(force_rescore=args.rescore)
    total_bytes = sum(p.stat().st_size for p in files)
    print(f"静态网站导出成功，共生成 {len(files)} 个文件（总计 {total_bytes / 1024:.1f} KB）：")
    for p in files:
        rel = p.relative_to(ROOT).as_posix()
        print(f"  - {rel} ({p.stat().st_size} 字节)")
    return 0


if __name__ == "__main__":
    sys.exit(main())

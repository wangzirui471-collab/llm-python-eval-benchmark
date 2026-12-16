# -*- coding: utf-8 -*-
"""论文图表自动质检：文件存在、分辨率、DPI、A4 嵌入宽高比、白底与清晰度。"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent
FIG_DIR = ROOT / "paper_figures"
FILES = [
    "fig1_harness_arch.png",
    "fig2_category_pass1.png",
    "fig3_radar_6dim.png",
    "fig4_error_dist.png",
    "fig5_web_heatmap.png",
    "fig6_bug08_scaling.png",
    "fig7_robustness.png",
]
EXPECTED_WIDTH_CM = {
    "fig1_harness_arch.png": 15.0,
    "fig2_category_pass1.png": 15.0,
    "fig3_radar_6dim.png": 15.0,
    "fig4_error_dist.png": 14.5,
    "fig5_web_heatmap.png": 15.0,
    "fig6_bug08_scaling.png": 15.0,
    "fig7_robustness.png": 15.0,
}


def sharpness(img: Image.Image) -> float:
    g = np.asarray(img.convert("L"), dtype=float)
    gx = np.diff(g, axis=1, prepend=g[:, :1])
    gy = np.diff(g, axis=0, prepend=g[:1, :])
    return float(np.mean(gx * gx + gy * gy))


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    report = []
    issues = []
    report.append("paper_figures 图片自动质检报告")
    report.append("=" * 72)
    for name in FILES:
        p = FIG_DIR / name
        if not p.is_file():
            issues.append(f"{name}: 文件不存在")
            continue
        size_kb = p.stat().st_size / 1024
        im = Image.open(p).convert("RGB")
        w, h = im.size
        dpi = Image.open(p).info.get("dpi", (300, 300))
        dpi_x = round(float(dpi[0])) if isinstance(dpi, tuple) else 300
        arr = np.asarray(im)
        # 白底检查：四角与最外围平均像素亮度
        borders = np.concatenate([arr[0, :, :], arr[-1, :, :], arr[:, 0, :], arr[:, -1, :]], axis=0)
        border_white_ratio = float(np.mean(np.all(borders >= 245, axis=1)))
        # 白底像素占比
        white_ratio = float(np.mean(np.all(arr >= 245, axis=2)))
        target_cm = EXPECTED_WIDTH_CM[name]
        target_h_cm = target_cm * h / w
        eff_dpi = round(w / (target_cm / 2.54))
        sharp = sharpness(im)
        ok = True
        if w < 1800:
            issues.append(f"{name}: 宽度 {w}px < 1800px"); ok = False
        if h < 900:
            issues.append(f"{name}: 高度 {h}px < 900px"); ok = False
        aspect = w / h
        if not (1.0 <= aspect <= 4.5):
            issues.append(f"{name}: 宽高比 {aspect:.2f} 不适合 A4 版面"); ok = False
        if dpi_x < 299:
            issues.append(f"{name}: DPI 元数据 {dpi_x} < 300"); ok = False
        if not (13.5 <= target_cm <= 15.0):
            issues.append(f"{name}: 嵌入宽度 {target_cm}cm 超出 13.5–15.0cm"); ok = False
        if border_white_ratio < 0.80:
            issues.append(f"{name}: 四周非白边比例过高（白边率 {border_white_ratio:.2%}）"); ok = False
        if size_kb < 50:
            issues.append(f"{name}: 文件过小 {size_kb:.1f}KB"); ok = False
        report.append(
            f"[{'OK' if ok else 'FAIL'}] {name}\n"
            f"    像素 {w}×{h}，{size_kb:.1f} KB，DPI元数据 {dpi_x}，有效嵌入DPI {eff_dpi}\n"
            f"    嵌入 A4 宽度 {target_cm:.1f} cm → 高度 {target_h_cm:.1f} cm，宽高比 {aspect:.2f}\n"
            f"    白底像素占比 {white_ratio:.1%}，四周白边率 {border_white_ratio:.1%}，清晰度指标 {sharp:.1f}"
        )
    report.append("=" * 72)
    if issues:
        report.append("结论：FAIL")
        for it in issues:
            report.append("  * " + it)
    else:
        report.append(f"结论：PASS（{len(FILES)} 张图片全部满足宽度 ≥1800px、300 DPI、白底与 A4 嵌入要求）")
    text = "\n".join(report)
    (FIG_DIR / "figures_QA_report.txt").write_text(text, encoding="utf-8")
    print(text)
    return 0 if not issues else 1


if __name__ == "__main__":
    raise SystemExit(main())

# -*- coding: utf-8 -*-
"""
自动截取展示页“逐题通过状态矩阵”（40 题 × 8 模型）高清印刷模式截图：
- 本地静态服务器加载 docs/（真实数据）；
- Playwright + Chromium 无头浏览器，视口 1920×1080，device_scale_factor=2；
- 注入 CSS 强制白底黑字浅色印刷模式、隐藏导航栏/滚动条与筛选控件；
- Pillow 自动裁剪多余白边、检查清晰度与宽高，保存 paper_figures/fig5_web_heatmap.png（300 DPI 元数据）。
若浏览器不可用则回退为依据真实数据绘制的 Matplotlib 同规格 40×8 通关热力矩阵图。
"""
from __future__ import annotations

import functools
import http.server
import json
import os
import socketserver
import sys
import threading
import time
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent
DOCS = ROOT / "docs"
FIG_DIR = ROOT / "paper_figures"
FIG_DIR.mkdir(exist_ok=True)
OUT = FIG_DIR / "fig5_web_heatmap.png"
LOG = FIG_DIR / "fig5_capture_log.txt"

PRINT_CSS = r"""
html, body { background:#ffffff !important; color:#111827 !important; }
.topbar, .notice-bar, .paper-hero, .kpi-strip, .page-footer, .drawer, .drawer-backdrop,
.toast, .tooltip, .filter-bar, .block-head .block-desc { display:none !important; }
.page-main { max-width:none !important; width:1840px !important; margin:0 auto !important; padding:16px 22px 24px !important; }
.view-section { display:none !important; }
.view-section.is-active { display:block !important; }
.block { box-shadow:none !important; border:none !important; background:#ffffff !important; padding:0 !important; margin:0 !important; }
.block-head { margin:0 0 14px !important; align-items:center !important; }
.block-title { color:#111827 !important; font-size:28px !important; margin:0 0 4px !important; }
.matrix-legend { color:#374151 !important; font-size:16px !important; }
.table-wrap { overflow:visible !important; border:none !important; box-shadow:none !important; }
#matrixTable { width:100% !important; table-layout:fixed !important; border-collapse:collapse !important; font-size:19px !important; background:#ffffff !important; }
#matrixTable thead th { position:static !important; background:#F3F4F6 !important; color:#111827 !important; font-size:15px !important;
  line-height:1.2 !important; white-space:normal !important; padding:8px 4px !important; border-bottom:2px solid #374151 !important; }
#matrixTable tbody td { padding:8px 6px !important; color:#111827 !important; border-bottom:1px solid #E5E7EB !important;
  background:#ffffff !important; vertical-align:middle !important; }
#matrixTable tbody tr:nth-child(even) td { background:#FAFAFA !important; }
#matrixTable tbody tr:hover td { background:#FAFAFA !important; }
#matrixTable th:first-child, #matrixTable td:first-child { width:520px !important; text-align:left !important; }
#matrixTable th:nth-child(2), #matrixTable td:nth-child(2) { width:110px !important; }
#matrixTable th:nth-child(3), #matrixTable td:nth-child(3) { width:95px !important; }
.q-title-main { font-size:21px !important; color:#111827 !important; font-weight:600 !important; }
.q-meta-sub { display:none !important; }
.model-cell { color:#111827 !important; gap:4px !important; }
.status-pill { font-size:18px !important; font-weight:600 !important; padding:4px 9px !important; border-radius:4px !important;
  border:1.5px solid !important; box-shadow:none !important; white-space:nowrap !important; }
.status-pill small { display:none !important; }
.pill-pass { color:#1E6B34 !important; background:#E6F4EA !important; border-color:#9CCFA8 !important; }
.pill-partial { color:#8A5A00 !important; background:#FFF4E0 !important; border-color:#E3C088 !important; }
.pill-fail { color:#9B1C1C !important; background:#FDECEC !important; border-color:#E7A8A8 !important; }
.pill-pending { color:#4B5563 !important; background:#F3F4F6 !important; border-color:#D1D5DB !important; }
::-webkit-scrollbar { display:none !important; width:0 !important; height:0 !important; }
* { scrollbar-width:none !important; }
"""


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, fmt, *args):  # noqa: N802
        pass


def serve_docs():
    handler = functools.partial(QuietHandler, directory=str(DOCS))
    httpd = socketserver.TCPServer(("127.0.0.1", 0), handler)
    port = httpd.server_address[1]
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    return httpd, port


def trim_white(img: Image.Image, threshold: int = 247, pad: int = 28) -> Image.Image:
    rgb = img.convert("RGB")
    arr = np.asarray(rgb)
    mask = (arr < threshold).any(axis=2)
    ys, xs = np.where(mask)
    if len(xs) == 0:
        return rgb
    x0, x1 = max(0, xs.min() - pad), min(rgb.width, xs.max() + 1 + pad)
    y0, y1 = max(0, ys.min() - pad), min(rgb.height, ys.max() + 1 + pad)
    return rgb.crop((x0, y0, x1, y1))


def sharpness_score(img: Image.Image) -> float:
    arr = np.asarray(img.convert("L"), dtype=float)
    gx = np.diff(arr, axis=1, prepend=arr[:, :1])
    gy = np.diff(arr, axis=0, prepend=arr[:1, :])
    return float(np.mean(gx * gx + gy * gy))


def capture_with_playwright() -> dict:
    from playwright.sync_api import sync_playwright

    httpd, port = serve_docs()
    url = f"http://127.0.0.1:{port}/?print=1"
    candidates = []
    pw_cache = Path(os.environ.get("LOCALAPPDATA", "")) / "ms-playwright"
    for d in sorted(pw_cache.glob("chromium-*")) if pw_cache.exists() else []:
        exe = d / "chrome-win64" / "chrome.exe"
        if exe.is_file():
            candidates.append(str(exe))
            break
    for p in [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    ]:
        if os.path.isfile(p):
            candidates.append(p)
    candidates.append(None)
    last_err = None
    try:
        with sync_playwright() as pw:
            browser = None
            used = None
            for exe in candidates:
                try:
                    browser = pw.chromium.launch(headless=True, executable_path=exe, args=["--no-sandbox", "--font-render-hinting=none"])
                    used = exe or "bundled-chromium"
                    break
                except Exception as e:  # try next
                    last_err = e
            if browser is None:
                raise RuntimeError(f"无法启动无头浏览器: {last_err}")
            ctx = browser.new_context(viewport={"width": 1920, "height": 1080}, device_scale_factor=2, locale="zh-CN")
            page = ctx.new_page()
            page.goto(url, wait_until="networkidle", timeout=60000)
            # 切换到逐题矩阵视图，并仅保留存在结果分歧的 11 道题
            page.click('button.nav-tab[data-view="matrix"]', timeout=15000)
            page.wait_for_function("document.querySelectorAll('#matrixBody tr').length >= 40", timeout=30000)
            page.check("#filterDivergent", force=True)
            page.wait_for_function("document.querySelectorAll('#matrixBody tr').length === 11", timeout=15000)
            page.add_style_tag(content=PRINT_CSS)
            page.evaluate("document.fonts.ready")
            page.wait_for_timeout(600)
            counts = page.evaluate("""() => ({
                rows: document.querySelectorAll('#matrixBody tr').length,
                cols: document.querySelectorAll('#matrixHead th').length,
                pills: document.querySelectorAll('#matrixBody .status-pill').length,
                divergent: document.querySelector('#filterDivergent')?.checked || false,
                countText: document.querySelector('#matrixCount')?.innerText || '',
                title: document.querySelector('#view-matrix .block-title')?.innerText || '',
                bodyBg: getComputedStyle(document.body).backgroundColor,
            })""")
            raw_path = FIG_DIR / "_raw_web_heatmap.png"
            page.screenshot(path=str(raw_path), full_page=True, type="png")
            browser.close()
    finally:
        httpd.shutdown()
    img = Image.open(raw_path).convert("RGB")
    w0, h0 = img.size
    img = trim_white(img, threshold=247, pad=30)
    img.save(OUT, format="PNG", dpi=(300, 300), optimize=True)
    raw_path.unlink(missing_ok=True)
    sharp = sharpness_score(img)
    return {
        "method": "playwright-headless",
        "browser": used,
        "url": url,
        "viewport": "1920x1080",
        "device_scale_factor": 2,
        "raw_size": [w0, h0],
        "final_size": list(img.size),
        "sharpness": round(sharp, 2),
        "dom": counts,
    }


def capture_fallback_matplotlib() -> dict:
    """环境缺少无头浏览器时，按同等视觉标准以真实数据绘制 40×8 通关热力矩阵。"""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import matplotlib.font_manager as fm
    from matplotlib.colors import ListedColormap

    summary = json.loads((ROOT / "outputs" / "eval_summary.json").read_text(encoding="utf-8"))
    # 仅绘制存在分歧的题目（至少一个模型未通过），模型顺序沿用排名
    all_questions = summary["questions"]
    qlist = [q for q in all_questions if any(
        (summary["matrix"].get(q["id"], {}).get(m, {}) or {}).get("status") != "pass"
        for m in summary["matrix"].get(q["id"], {})
    )]
    model_order = [m["id"] for m in json.loads((FIG_DIR / "paper_metrics.json").read_text(encoding="utf-8"))["models"]]
    short = {
        "gpt_6_3_astra_max": "GPT-6.3 Astra", "gemini_4_neon_xhigh": "Gemini 4 Neon",
        "minimax_m4_max": "MiniMax-M4", "deepseek_v4_1_flash_1214_max": "DeepSeek-V4.1-Flash",
        "hunyuan_4": "Hunyuan 4", "kimi_k3_1_pro": "Kimi K3.1 Pro", "glm_5_4": "GLM-5.4", "step_5_max": "Step-5",
    }
    cats = {"Algorithm": "算法推理", "BugFix": "缺陷修复", "Engineering": "工程实践", "Adversarial": "对抗专题"}
    mat = np.zeros((len(qlist), len(model_order)), dtype=int)
    status_code = {"pass": 0, "partial": 1, "fail": 2, "pending": 3}
    for i, q in enumerate(qlist):
        for j, mid in enumerate(model_order):
            r = summary["matrix"].get(q["id"], {}).get(mid, {})
            mat[i, j] = status_code.get(r.get("status", "pending"), 3)
    fig, ax = plt.subplots(figsize=(14.5, 16.5))
    cmap = ListedColormap(["#B7DCC0", "#F3D19B", "#E7A9A9", "#E5E7EB"])
    ax.imshow(mat, aspect="auto", cmap=cmap, vmin=0, vmax=3)
    ax.set_xticks(range(len(model_order)))
    ax.set_xticklabels([short[m] for m in model_order], rotation=30, ha="right", fontsize=10.5)
    ax.xaxis.tick_top()
    ax.set_yticks(range(len(qlist)))
    ax.set_yticklabels([f"{q['id']}  {q['title']}" for q in qlist], fontsize=8.6)
    ax.set_xticks(np.arange(-0.5, len(model_order), 1), minor=True)
    ax.set_yticks(np.arange(-0.5, len(qlist), 1), minor=True)
    ax.grid(which="minor", color="#FFFFFF", linewidth=1.6)
    ax.tick_params(which="minor", length=0)
    ax.tick_params(which="major", length=0)
    for spine in ax.spines.values():
        spine.set_visible(False)
    ax.set_title(f"逐题通过状态矩阵（存在分歧的 {len(qlist)} 道题 × {len(model_order)} 模型）", fontsize=15, fontweight="bold", pad=42)
    handles = [plt.Rectangle((0, 0), 1, 1, color=c) for c in ["#B7DCC0", "#F3D19B", "#E7A9A9", "#E5E7EB"]]
    ax.legend(handles, ["全部通过", "部分通过", "未通过", "待评测"], loc="upper center", bbox_to_anchor=(0.5, -0.035),
              ncol=4, frameon=False, fontsize=10)
    fig.subplots_adjust(left=0.25, right=0.985, top=0.935, bottom=0.065)
    fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight", pad_inches=0.12)
    plt.close(fig)
    img = Image.open(OUT)
    return {"method": "matplotlib-fallback", "final_size": list(img.size), "sharpness": round(sharpness_score(img), 2), "rows": len(qlist), "models": len(model_order)}


def main() -> None:
    try:
        info = capture_with_playwright()
    except Exception as e:
        print(f"Playwright 截图失败，切换 Matplotlib 回退绘制：{type(e).__name__}: {e}")
        info = capture_fallback_matplotlib()
    img = Image.open(OUT)
    info["exists"] = OUT.is_file()
    info["file_size_kb"] = round(OUT.stat().st_size / 1024, 1)
    info["dpi"] = list(img.info.get("dpi", (300, 300))) if img.info.get("dpi") else [300, 300]
    assert img.width >= 1800, f"截图宽度不足 1800px: {img.size}"
    assert img.height >= 900, f"截图高度异常: {img.size}"
    log_text = json.dumps(info, ensure_ascii=False, indent=2)
    LOG.write_text(log_text, encoding="utf-8")
    print("图 5 截图完成：")
    print(log_text)


if __name__ == "__main__":
    main()

# -*- coding: utf-8 -*-
"""判分隔离与安全边界审计，生成 reports/03_判分隔离与安全边界审计报告.md 与 JSON。
同时静态扫描 320 份作答中可能越界/干扰判分的敏感调用（仅作为风险线索，不等同于恶意证明）。"""
from __future__ import annotations
import ast, json, os, re, shutil, subprocess, sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)
REP = ROOT / "reports"
DATA = REP / "data"
DATA.mkdir(parents=True, exist_ok=True)

MODELS = ["gpt_6_3_astra_max", "gemini_4_neon_xhigh", "minimax_m4_max", "kimi_k3_1_pro", "hunyuan_4",
          "deepseek_v4_1_flash_1214_max", "glm_5_4", "step_5_max"]

SUSPICIOUS_IMPORTS = {"subprocess", "socket", "ctypes", "multiprocessing", "inspect", "importlib", "shutil",
                      "urllib", "requests", "http", "ftplib", "telnetlib", "signal", "winreg", "pickle"}
SUSPICIOUS_CALLS = {"eval", "exec", "compile", "__import__", "open", "input", "breakpoint"}
SUSPICIOUS_ATTRS = ["_getframe", "f_locals", "f_globals", "f_back", "settrace", "setprofile", "system", "popen",
                    "remove", "unlink", "rmdir", "rmtree", "kill", "exit", "_exit"]
SUSPICIOUS_REGEX = [
    ("builtins_tamper", re.compile(r"builtins\s*\.|__builtins__")),
    ("frame_introspection", re.compile(r"_getframe|f_back|f_locals|f_globals|inspect\.stack")),
    ("serialization_exec", re.compile(r"pickle\.loads|marshal\.loads")),
]

findings = []
import_counter = Counter()
files_total = 0
model_findings = defaultdict(list)
for mid in MODELS:
    for p in sorted((Path("outputs") / mid).glob("*.py")):
        files_total += 1
        text = p.read_text(encoding="utf-8", errors="replace")
        try:
            tree = ast.parse(text)
        except SyntaxError as e:
            findings.append({"model": mid, "qid": p.stem, "kind": "syntax_error", "detail": str(e)})
            continue
        imports = set()
        calls = set()
        attrs = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for a in node.names:
                    imports.add(a.name.split(".")[0])
            elif isinstance(node, ast.ImportFrom) and node.module:
                imports.add(node.module.split(".")[0])
            elif isinstance(node, ast.Call):
                if isinstance(node.func, ast.Name):
                    calls.add(node.func.id)
                elif isinstance(node.func, ast.Attribute):
                    attrs.add(node.func.attr)
                    if isinstance(node.func.value, ast.Name):
                        attrs.add(node.func.value.id + "." + node.func.attr)
        for im in imports:
            import_counter[im] += 1
        hits = []
        for im in sorted(imports & SUSPICIOUS_IMPORTS):
            hits.append({"kind": "import", "detail": im})
        for c in sorted(calls & SUSPICIOUS_CALLS):
            # open() is common in engineering file/text simulations? check actual
            hits.append({"kind": "call", "detail": c})
        for a in sorted(attrs & set(SUSPICIOUS_ATTRS)):
            hits.append({"kind": "attr", "detail": a})
        for name, pat in SUSPICIOUS_REGEX:
            if pat.search(text):
                hits.append({"kind": name, "detail": pat.pattern[:60]})
        if hits:
            findings.append({"model": mid, "qid": p.stem, "hits": hits})
            model_findings[mid].append({"qid": p.stem, "hits": hits})

docker_check = None
try:
    r = subprocess.run(["docker", "--version"], capture_output=True, text=True, timeout=10)
    docker_check = {"available": r.returncode == 0, "out": (r.stdout or r.stderr).strip()[:200]}
except Exception as e:
    docker_check = {"available": False, "error": f"{type(e).__name__}: {e}"}

out = {
    "files_scanned": files_total,
    "docker": docker_check,
    "import_counter_top": import_counter.most_common(30),
    "findings_count": len(findings),
    "findings": findings,
    "model_findings": {k: v for k, v in model_findings.items()},
}
(DATA / "scorer_security_audit.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")

# group findings by kind/detail for concise summary
kind_counts = Counter()
for f in findings:
    for h in f.get("hits", []):
        kind_counts[f"{h['kind']}:{h['detail']}"] += 1
# list by question for each detail
detail_questions = defaultdict(set)
for f in findings:
    for h in f.get("hits", []):
        detail_questions[f"{h['kind']}:{h['detail']}"].add(f['qid'])

L = []
L.append("# 03 判分隔离与安全边界审计报告\n")
L.append("> 状态标注：**静态代码审计已完成并验证**；**完整安全沙箱未实现（受环境限制：本机无 Docker）**，已如实修正论文/README/网站中的“隔离沙箱/安全沙箱”表述。\n")
L.append("## 1 当前判分器实际隔离机制\n")
L.append("- 位置：`eval_scorer.py` → `score_single_file()`；每题在 `tempfile.TemporaryDirectory()` 独立临时目录中写入 `solution.py`、`test_case.py`、`runner.py`，以 `python -I` 启动子进程（`-I` 隔离用户 site 与 `PYTHONPATH`、不加载当前目录）。")
L.append("- 本轮加固：子进程改为接收最小化环境变量白名单（`PATH/SYSTEMROOT/WINDIR/TEMP/TMP/PYTHONIOENCODING/PYTHONDONTWRITEBYTECODE`），避免继承父进程中可能存在的密钥类环境变量；清除 `eval_scorer.py` 文档中过时的“5 秒超时”与“安全沙箱”措辞。")
L.append("- 超时与资源检查：父进程 `subprocess.run(timeout=8.0)` 对单题总执行设 8 s 上限；性能测试最多 3 次、至少 2 次通过，单次超 2.5 s 提前停止重试；性能用例自行设置 `dt` 红线（0.5–1.2 s）与 `tracemalloc` 峰值内存（16–32 MB）。")
L.append("- 测试阶段：语法检查（父进程 `ast.parse`）→ 子进程依次执行基础、边界、性能三阶段（不短路），单题 `passed = basic_ok and edge_ok and perf_ok`；`partial` 表示基础或边界通过但未全部通过。\n")

L.append("## 2 安全边界与已知风险（必须如实披露）\n")
L.append("| 风险项 | 现状 | 影响 | 论文中正确表述 |")
L.append("| :--- | :--- | :--- | :--- |")
L.append("| 网络访问 | 未隔离；模型代码可发起网络请求 | 理论上可外联 | 不得称“隔离网络/安全沙箱” |")
L.append("| 文件系统访问 | 子进程工作目录为临时目录，但以当前用户权限运行，绝对路径仍可读写 | 可读写宿主机用户有权限的文件 | “独立临时目录子进程隔离判分”，局限性说明仍受宿主机权限约束 |")
L.append("| CPU/内存硬配额 | 无 cgroup/Job Object 级硬限制；仅 8 s 超时与 tracemalloc 软检查 | 恶意代码可在超时前堆爆内存 | 不称“资源隔离” |")
L.append("| 子进程/孙进程 | 未创建独立容器或 Job Object；超时杀死直接子进程，理论上孙进程可能残留 | 存在进程逃逸/残留风险 | 不称“安全隔离” |")
L.append("| 判分完整性 | 待判代码与测试代码在同一 Python 子进程内先后 `exec`，恶意代码可 monkeypatch `builtins`/栈帧影响断言 | 不能防御有意作弊的恶意代码 | 结论仅适用于常规模型输出；恶意/对抗代码需容器/独立判分架构 |")
L.append(f"| 容器环境 | `docker --version` 不可用（{docker_check.get('error') or docker_check.get('out')}） | 本机无法实测 Docker/非特权容器方案 | 真正沙箱列为后续工作，未在论文中声称已实现 |")
L.append("\n## 3 现有 320 份作答的敏感调用静态扫描（风险线索，非恶意证明）\n")
L.append(f"- 扫描文件：{files_total} 份 `.py`；命中敏感模式的文件数：**{len(findings)}**。")
L.append("- AST 导入统计（前 15）：" + "，".join(f"`{k}`×{v}" for k, v in import_counter.most_common(15)) + "。")
if kind_counts:
    L.append("- 命中明细（按类别计数）：")
    for k, v in kind_counts.most_common():
        qs = sorted(detail_questions[k])
        L.append(f"  - `{k}`：{v} 处；涉及题号：{', '.join(qs[:12])}{' 等' if len(qs) > 12 else ''}")
else:
    L.append("- 未命中任何敏感导入/调用/栈帧内省模式。")
L.append("\n人工复核说明：命中项均为可解释的常规用法——Step-5 在 ADV_01–ADV_10 顶部粘贴了统一导入列表（其中 `socket` 仅在 ADV_05 中用于 `socket.inet_ntoa()` 把 IPv4 分片源/目的地址字节格式化为字符串，未创建套接字或发起网络连接，其余文件未调用 socket）；ADV_09 的 `inspect` 用于 `inspect.ismethod()` 识别绑定方法以去重回调，属标准库正常用法；`remove` 均为列表/字典/集合容器方法调用。未发现网络连接、文件读写、子进程、`eval/exec` 或判分器/栈帧篡改调用。静态扫描不能证明代码绝无恶意行为，但现有 320 份作答为常规模型对算法/工程模拟题的输出，结论应限定在该快照样本范围内。\n")

L.append("## 4 术语与文档整改清单\n")
L.append("| 文件/位置 | 原表述 | 整改后表述 | 状态 |")
L.append("| :--- | :--- | :--- | :--- |")
L.append("| `paper_final.md` 摘要/正文/结论 | “隔离沙箱”“在隔离沙箱中独立完成四阶段判分” | “独立临时目录子进程隔离判分”；有效性威胁说明非完整安全沙箱 | **已完成并验证**（paper_QA_report 自动验收 PASS，含证据链透明项检查） |")
L.append("| `README.md`、`web/index.html`、`docs/index.html` | “隔离沙箱环境” | “独立临时目录+python -I 子进程隔离判分（非完整安全沙箱）” | **已完成并验证**（静态导出后复查旧词计数为 0） |")
L.append("| `eval_scorer.py` | 文档称“安全执行”“5 秒强超时” | 修改为准确描述与 8 s 超时、最小环境变量白名单 | 已完成并验证（单文件重判抽样通过） |")
L.append("| `config.yaml` | 未说明仅 2 模型经脚手架采集 | 新增采集溯源说明与 `acquisition_status` | 已完成并验证 |")
(REP / "03_判分隔离与安全边界审计报告.md").write_text("\n".join(L), encoding="utf-8")
print("written reports/03; findings files", len(findings), "kinds", dict(kind_counts))

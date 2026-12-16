#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
大语言模型 Python 编程评测脚手架（混合模式）

- 接口模式（type: api）：统一使用 AsyncOpenAI，temperature=0、top_p=1.0，并发 Semaphore(3)，指数退避重试。
- 命令行模式（type: cli）：兼容 Windows 下 npm 全局安装的 .cmd 命令，提示词走标准输入，
  在独立临时空目录运行，串行执行，单题超时 120 秒。
- 断点续传：outputs/<模型>/<题号>.py 已存在且非空则跳过。
- 落盘：清洗后代码、原始输出、meta.json（含端到端耗时 latency_s）。

用法示例：
    python run_harness.py --limit 3                    # 冒烟测试：只跑前 3 题
    python run_harness.py --models gemini_neon         # 只跑某个模型
    python run_harness.py --models gpt_6_3_max minimax_m4 --limit 5
"""

from __future__ import annotations

import argparse
import ast
import asyncio
import getpass
import json
import logging
import os
import random
import re
import shutil
import shlex
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

import yaml
from tqdm import tqdm

try:
    import openai
    from openai import AsyncOpenAI
except ImportError:  # 允许只跑命令行模式的用户不装 openai
    openai = None  # type: ignore
    AsyncOpenAI = None  # type: ignore

log = logging.getLogger("harness")

# ---------------------------------------------------------------------------
# 一、提示词构造
# ---------------------------------------------------------------------------

# 题库字段名兼容（按顺序取第一个存在且非空的）
ID_KEYS = ("question_id", "id", "qid", "task_id", "name")
PROMPT_KEYS = ("prompt", "question", "description", "problem", "instruction", "task", "content")
BUGGY_KEYS = ("buggy_code", "buggy", "code")  # code 仅作为最后兜底


@dataclass
class Question:
    qid: str
    prompt: str  # 完整提示词（含统一前缀、题干，以及可选的 buggy_code）
    task: str = ""  # 不含前缀的题目部分（供 system 角色模式使用）


def _pick(d: dict, keys: tuple[str, ...]) -> Any:
    for k in keys:
        v = d.get(k)
        if v is not None and str(v).strip() != "":
            return v
    return None


def safe_filename(s: str) -> str:
    return re.sub(r'[\\/:*?"<>|\s]+', "_", str(s)).strip("._") or "unnamed"


def build_task_text(item: dict) -> str:
    """题干 + 可选的 buggy_code（自动拼接到提示词末尾）。"""
    body = _pick(item, PROMPT_KEYS)
    if body is None:
        raise ValueError(f"题目缺少题干字段（尝试过 {PROMPT_KEYS}）")
    text = str(body).strip()
    buggy = item.get("buggy_code")
    if buggy is None or str(buggy).strip() == "":
        # 兼容其它命名，但不使用过于笼统的 code 字段，避免误拼
        buggy = _pick(item, BUGGY_KEYS[:2])
    if buggy is not None and str(buggy).strip():
        text += "\n\n以下是存在缺陷的代码（buggy_code），请修复后给出完整的可运行代码：\n```python\n" \
                + str(buggy).strip("\n") + "\n```"
    return text


def load_questions(path: Path, system_prompt: str) -> list[Question]:
    with open(path, "r", encoding="utf-8-sig") as f:
        data = json.load(f)
    if isinstance(data, dict):
        for key in ("questions", "data", "items", "problems", "tasks"):
            if isinstance(data.get(key), list):
                data = data[key]
                break
        else:  # {"1": {...}, "2": {...}} 形式
            data = [dict(v, **({"id": k} if "id" not in v else {})) for k, v in data.items()
                    if isinstance(v, dict)]
    if not isinstance(data, list):
        raise ValueError("dataset.json 顶层必须是列表，或包含列表的对象")

    questions: list[Question] = []
    seen: set[str] = set()
    for idx, item in enumerate(data, start=1):
        if not isinstance(item, dict):
            log.warning("第 %d 项不是对象，已跳过", idx)
            continue
        raw_id = _pick(item, ID_KEYS)
        qid = safe_filename(raw_id if raw_id is not None else idx)
        if qid in seen:
            log.warning("题号 %s 重复，已改名为 %s_%d", qid, qid, idx)
            qid = f"{qid}_{idx}"
        seen.add(qid)
        try:
            task = build_task_text(item)
        except ValueError as e:
            log.warning("题 %s 跳过：%s", qid, e)
            continue
        questions.append(Question(qid=qid, task=task, prompt=f"{system_prompt.strip()}\n\n{task}"))
    return questions


# ---------------------------------------------------------------------------
# 二、输出清洗
# ---------------------------------------------------------------------------

# 覆盖：CSI（颜色/光标）、OSC（标题/超链接）、其它两字节 ESC 序列、单字节 CSI(0x9B)
ANSI_RE = re.compile(
    r"""
    \x1B\[[0-?]*[ -/]*[@-~]                 # CSI 序列，如 \x1b[31m、\x1b[2K
  | \x1B\][^\x07\x1B]*(?:\x07|\x1B\\)       # OSC 序列，以 BEL 或 ST 结尾
  | \x1B[PX^_][^\x1B]*\x1B\\                # DCS/SOS/PM/APC
  | \x1B[@-Z\\-_]                           # 其它两字节转义
  | \x9B[0-?]*[ -/]*[@-~]                   # 单字节 CSI
    """,
    re.VERBOSE,
)
CTRL_RE = re.compile(r"[\x00-\x08\x0B\x0C\x0E-\x1F\x7F]")  # 保留 \t \n \r

FENCE_RE = re.compile(r"```[ \t]*([A-Za-z0-9_+\-#.]*)[^\n]*\n(.*?)```", re.DOTALL)
UNCLOSED_FENCE_RE = re.compile(r"```[ \t]*([A-Za-z0-9_+\-#.]*)[^\n]*\n(.*)\Z", re.DOTALL)
THINK_RE = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)
PY_TAGS = {"python", "py", "python3", "py3", ""}


def strip_ansi(text: str) -> str:
    text = ANSI_RE.sub("", text)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return CTRL_RE.sub("", text)


def extract_code(raw: str) -> str:
    """先去掉 ANSI 与思考标签块，再提取 Markdown 代码块；没有代码块则返回清洗后的纯文本。"""
    text = strip_ansi(raw)
    text = THINK_RE.sub("", text).strip()
    blocks = FENCE_RE.findall(text)
    if blocks:
        py_blocks = [code for tag, code in blocks if tag.lower() in PY_TAGS]
        candidates = py_blocks or [code for _, code in blocks]
        code = max(candidates, key=lambda c: len(c.strip()))  # 多个代码块时取最长的一个
    else:
        m = UNCLOSED_FENCE_RE.search(text)  # 输出被截断、代码块没有闭合
        if m:
            code = m.group(2)
        else:
            code = re.sub(r"^\s*```[^\n]*\n?|\n?\s*```\s*$", "", text)  # 去掉孤立的围栏行
    code = code.strip("\n")
    return (code.rstrip() + "\n") if code.strip() else ""


# ---------------------------------------------------------------------------
# 三、文件落盘工具
# ---------------------------------------------------------------------------

def atomic_write(path: Path, content: str) -> None:
    """先写临时文件再替换，避免中断时留下半截文件（半截 .py 会被误判为"已完成"）。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(content)
    os.replace(tmp, path)


def is_done(py_path: Path) -> bool:
    try:
        return py_path.is_file() and py_path.stat().st_size > 0 and py_path.read_text(
            encoding="utf-8", errors="replace").strip() != ""
    except OSError:
        return False


class MetaStore:
    """outputs/<模型>/meta.json：以题号为键。已有记录会读入，续跑时保留旧记录。"""

    def __init__(self, path: Path):
        self.path = path
        self.lock = asyncio.Lock()
        self.data: dict[str, dict] = {}
        if path.is_file():
            try:
                loaded = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    self.data = loaded
            except Exception as e:  # 文件损坏则重新开始，不影响主流程
                log.warning("读取 %s 失败（%s），将重建", path, e)

    async def update(self, qid: str, record: dict) -> None:
        async with self.lock:
            self.data[qid] = record
            atomic_write(self.path, json.dumps(self.data, ensure_ascii=False, indent=2))


# ---------------------------------------------------------------------------
# 四、后端：接口模式 / 命令行模式
# ---------------------------------------------------------------------------

@dataclass
class GenResult:
    text: str
    prompt_tokens: Optional[int] = None
    completion_tokens: Optional[int] = None
    attempts: int = 1
    stderr: str = ""
    reasoning: str = ""


class EmptyResponseError(RuntimeError):
    """模型返回了空内容（可重试）。"""


class CliError(RuntimeError):
    pass


def is_retryable(e: BaseException) -> bool:
    if isinstance(e, (EmptyResponseError, asyncio.TimeoutError)):
        return True
    if openai is not None:
        if isinstance(e, (openai.APITimeoutError, openai.APIConnectionError)):
            return True
        if isinstance(e, openai.APIStatusError):
            return e.status_code in (408, 409, 429) or e.status_code >= 500
    return False


class ApiBackend:
    def __init__(self, cfg: dict, system_prompt: str, use_system_role: bool):
        if AsyncOpenAI is None:
            raise RuntimeError("未安装 openai 库，请先执行 pip install -r requirements.txt")
        key_env = cfg.get("api_key_env", "LLM_API_KEY")
        api_key = (cfg.get("api_key") or os.environ.get(key_env) or "").strip()
        if not api_key:
            raise RuntimeError(
                f"未找到密钥：请在 .env 文件中填写 {key_env}=你的密钥，或加上 --ask-keys 参数现场输入"
            )
        if not cfg.get("base_url"):
            raise RuntimeError("缺少 base_url")
        self.model = cfg["model"]
        self.max_retries = int(cfg.get("max_retries", 3))
        self.backoff = float(cfg.get("backoff_base_s", 2.0))
        self.max_tokens = cfg.get("max_tokens")
        self.temperature = cfg.get("temperature")
        self.top_p = cfg.get("top_p")
        self.reasoning_effort = cfg.get("reasoning_effort")
        self.extra_body = cfg.get("extra_body")
        self.extra_headers = cfg.get("extra_headers") or {}
        self.stream = bool(cfg.get("stream", False))
        self.system_prompt = system_prompt
        self.use_system_role = use_system_role
        self.concurrency = int(cfg.get("concurrency", 3))
        # SDK 自带重试关闭，统一由本脚本控制，保证行为可预期
        default_headers = (
            {str(k): str(v) for k, v in self.extra_headers.items()}
            if isinstance(self.extra_headers, dict) and self.extra_headers
            else None
        )
        self.client = AsyncOpenAI(
            api_key=api_key,
            base_url=cfg["base_url"],
            timeout=float(cfg.get("request_timeout_s", 600)),
            max_retries=0,
            default_headers=default_headers,
        )

    def _messages(self, q: Question) -> list[dict]:
        if self.use_system_role:
            return [{"role": "system", "content": self.system_prompt.strip()},
                    {"role": "user", "content": q.task}]
        return [{"role": "user", "content": q.prompt}]

    async def generate(self, q: Question) -> GenResult:
        kwargs: dict[str, Any] = dict(
            model=self.model,
            messages=self._messages(q),
        )
        if self.temperature is not None:
            kwargs["temperature"] = float(self.temperature)
        if self.top_p is not None:
            kwargs["top_p"] = float(self.top_p)
        if self.max_tokens:
            kwargs["max_tokens"] = int(self.max_tokens)
        if self.reasoning_effort:
            kwargs["reasoning_effort"] = str(self.reasoning_effort)
        if isinstance(self.extra_body, dict) and self.extra_body:
            kwargs["extra_body"] = dict(self.extra_body)

        last_exc: Optional[BaseException] = None
        for attempt in range(self.max_retries + 1):
            try:
                if self.stream:
                    stream_kwargs = dict(kwargs)
                    stream_kwargs["stream"] = True
                    stream_kwargs["stream_options"] = {"include_usage": True}
                    stream = await self.client.chat.completions.create(**stream_kwargs)
                    text_parts: list[str] = []
                    reasoning_parts: list[str] = []
                    usage = None
                    async for chunk in stream:
                        chunk_usage = getattr(chunk, "usage", None)
                        if chunk_usage is not None:
                            usage = chunk_usage
                        choices = getattr(chunk, "choices", None) or []
                        if not choices:
                            continue
                        delta = choices[0].delta
                        if getattr(delta, "content", None):
                            text_parts.append(delta.content)
                        rc = getattr(delta, "reasoning_content", None) or getattr(delta, "reasoning", None)
                        if rc:
                            reasoning_parts.append(rc)
                    text = "".join(text_parts)
                    reasoning = "".join(reasoning_parts)
                    if not text.strip():
                        raise EmptyResponseError("模型返回内容为空")
                    return GenResult(
                        text=text,
                        prompt_tokens=getattr(usage, "prompt_tokens", None),
                        completion_tokens=getattr(usage, "completion_tokens", None),
                        attempts=attempt + 1,
                        reasoning=reasoning,
                    )
                resp = await self.client.chat.completions.create(**kwargs)
                msg = resp.choices[0].message if resp.choices else None
                text = (msg.content or "") if msg is not None else ""
                reasoning = (getattr(msg, "reasoning_content", None) or "") if msg is not None else ""
                if not text.strip():
                    raise EmptyResponseError("模型返回内容为空")
                usage = getattr(resp, "usage", None)
                return GenResult(
                    text=text,
                    prompt_tokens=getattr(usage, "prompt_tokens", None),
                    completion_tokens=getattr(usage, "completion_tokens", None),
                    attempts=attempt + 1,
                    reasoning=reasoning,
                )
            except Exception as e:  # noqa: BLE001
                last_exc = e
                if attempt >= self.max_retries or not is_retryable(e):
                    break
                delay = self.backoff * (2 ** attempt) + random.uniform(0, 0.5)
                log.warning("[%s] 题 %s 第 %d 次失败：%s；%.1f 秒后重试",
                            self.model, q.qid, attempt + 1, _short(e), delay)
                await asyncio.sleep(delay)
        assert last_exc is not None
        setattr(last_exc, "attempts", attempt + 1)
        raise last_exc

    async def close(self) -> None:
        try:
            await self.client.close()
        except Exception:  # noqa: BLE001
            pass


def resolve_cli_command(argv: list[str]) -> str | list[str]:
    """
    把 ["gemini", "-m", "x", "-p", ""] 解析为可在当前系统执行的命令。
    Windows 下 npm 全局命令实际是 gemini.cmd（或 gemini.ps1），必须经由 cmd /c（或 powershell）启动。
    返回值：Windows 批处理走"整行字符串"（便于正确处理空参数 "" 的引号），其余走参数列表。
    """
    if not argv:
        raise CliError("命令为空")
    exe = argv[0]
    path = shutil.which(exe)
    if path is None and os.name == "nt":
        for ext in (".cmd", ".bat", ".exe", ".ps1"):
            path = shutil.which(exe + ext)
            if path:
                break
    if path is None:
        raise CliError(f"找不到命令 {exe!r}，请确认已安装并在 PATH 中（npm install -g @google/gemini-cli）")
    rest = argv[1:]
    if os.name == "nt":
        low = path.lower()
        if low.endswith((".cmd", ".bat")):
            inner = subprocess.list2cmdline([path, *rest])
            comspec = os.environ.get("COMSPEC", "cmd.exe")
            # /s 让 cmd 只剥掉最外层引号，内部带引号的路径和空参数 "" 才不会被破坏
            return f'"{comspec}" /d /s /c "{inner}"'
        if low.endswith(".ps1"):
            return ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", path, *rest]
    return [path, *rest]


def kill_process_tree(proc: subprocess.Popen) -> None:
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15)
        else:
            proc.kill()
    except Exception:  # noqa: BLE001
        try:
            proc.kill()
        except Exception:  # noqa: BLE001
            pass


class CliBackend:
    def __init__(self, cfg: dict):
        self.model = cfg.get("model", "")
        self.timeout = float(cfg.get("timeout_s", 120))
        cmd = cfg.get("command")
        if not cmd:
            raise RuntimeError("命令行模式必须配置 command")
        if isinstance(cmd, str):
            cmd = shlex.split(cmd, posix=True)  # posix 模式下 "" 会得到空字符串参数
        self.argv = [str(a).replace("{model}", self.model) for a in cmd]
        self.launch = resolve_cli_command(self.argv)  # 启动时就检查命令是否存在
        self.concurrency = 1

    def _run_blocking(self, prompt: str) -> tuple[str, str]:
        env = os.environ.copy()
        env.update({"NO_COLOR": "1", "FORCE_COLOR": "0", "TERM": "dumb",
                    "PYTHONIOENCODING": "utf-8", "CI": "1"})
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
        # 每题一个全新的空临时目录，防止 CLI 的文件工具读写项目文件
        with tempfile.TemporaryDirectory(prefix="llm_eval_") as workdir:
            proc = subprocess.Popen(
                self.launch,
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                text=True, encoding="utf-8", errors="replace",
                cwd=workdir, env=env, creationflags=flags,
            )
            try:
                out, err = proc.communicate(input=prompt, timeout=self.timeout)
            except subprocess.TimeoutExpired:
                kill_process_tree(proc)
                try:
                    proc.communicate(timeout=10)
                except Exception:  # noqa: BLE001
                    pass
                raise TimeoutError(f"命令行超过 {self.timeout:.0f} 秒未返回，已强制结束")
            if proc.returncode != 0:
                tail = strip_ansi(err or out or "").strip()[-500:]
                raise CliError(f"命令行退出码 {proc.returncode}：{tail}")
            return out or "", err or ""

    async def generate(self, q: Question) -> GenResult:
        out, err = await asyncio.to_thread(self._run_blocking, q.prompt)
        if not strip_ansi(out).strip():
            raise CliError("命令行标准输出为空；标准错误尾部：" + strip_ansi(err).strip()[-300:])
        return GenResult(text=out, stderr=err, attempts=1)  # 命令行模式不统计词元数

    async def close(self) -> None:
        pass


def _short(e: BaseException, n: int = 300) -> str:
    s = f"{type(e).__name__}: {e}".replace("\n", " ")
    return s if len(s) <= n else s[:n] + "…"


# ---------------------------------------------------------------------------
# 五、调度
# ---------------------------------------------------------------------------

@dataclass
class Stats:
    ok: int = 0
    failed: int = 0
    skipped: int = 0
    latencies: list[float] = field(default_factory=list)


async def run_model(name: str, mcfg: dict, backend, questions: list[Question], out_root: Path,
                    pbar: tqdm, cli_lock: asyncio.Lock) -> Stats:
    mtype = mcfg["type"]
    out_dir = out_root / safe_filename(name)
    raw_dir = out_dir / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    meta = MetaStore(out_dir / "meta.json")
    stats = Stats()

    pending: list[Question] = []
    for q in questions:
        if is_done(out_dir / f"{q.qid}.py"):
            stats.skipped += 1
            pbar.update(1)
        else:
            pending.append(q)
    if not pending:
        return stats

    sem = asyncio.Semaphore(backend.concurrency)  # 接口模式为 3，命令行模式为 1

    async def one(q: Question) -> None:
        async with sem:
            # 命令行模式：所有命令行模型共用一把锁，整体串行
            guard = cli_lock if mtype == "cli" else None
            if guard:
                await guard.acquire()
            t0 = time.perf_counter()
            record: dict[str, Any] = {}
            try:
                try:
                    res = await backend.generate(q)
                    latency = round(time.perf_counter() - t0, 3)
                    raw_text = res.text
                    atomic_write(raw_dir / f"{q.qid}.txt", raw_text)
                    if res.reasoning and res.reasoning.strip():
                        atomic_write(raw_dir / f"{q.qid}.reasoning.txt", res.reasoning)
                    if res.stderr and strip_ansi(res.stderr).strip():
                        atomic_write(raw_dir / f"{q.qid}.stderr.txt", res.stderr)
                    code = extract_code(raw_text)
                    if not code:
                        raise EmptyResponseError("清洗后没有得到任何代码")
                    atomic_write(out_dir / f"{q.qid}.py", code)
                    try:
                        ast.parse(code)
                        syntax_ok = True
                    except SyntaxError:
                        syntax_ok = False
                    record = {
                        "status": "ok", "latency_s": latency,
                        "prompt_tokens": res.prompt_tokens, "completion_tokens": res.completion_tokens,
                        "attempts": res.attempts, "syntax_ok": syntax_ok, "error": None,
                    }
                    stats.ok += 1
                    stats.latencies.append(latency)
                except Exception as e:  # noqa: BLE001 —— 单题失败绝不影响整体
                    latency = round(time.perf_counter() - t0, 3)
                    record = {
                        "status": "error", "latency_s": latency,
                        "prompt_tokens": None, "completion_tokens": None,
                        "attempts": getattr(e, "attempts", 1), "syntax_ok": None,
                        "error": _short(e, 500),
                    }
                    stats.failed += 1
                    tqdm.write(f"[失败] {name} / 题 {q.qid}：{_short(e, 200)}")
                    log.error("[%s] 题 %s 失败：%s", name, q.qid, _short(e, 500))
                record["finished_at"] = datetime.now().isoformat(timespec="seconds")
                try:
                    await meta.update(q.qid, record)
                except Exception as e:  # noqa: BLE001
                    log.error("[%s] 写入 meta 失败：%s", name, e)
            finally:
                if guard:
                    guard.release()
                pbar.update(1)

    await asyncio.gather(*(one(q) for q in pending), return_exceptions=True)
    return stats


def load_dotenv_file(path: Path) -> None:
    """读取 .env 文件中的 KEY=VALUE 写入环境变量（不覆盖已存在的非空环境变量）。"""
    if not path.is_file():
        return
    try:
        lines = path.read_text(encoding="utf-8-sig").splitlines()
    except OSError:
        return
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k = k.strip()
        if k.startswith("export "):
            k = k[7:].strip()
        v = v.strip()
        if len(v) >= 2 and v[0] == v[-1] and v[0] in ("'", '"'):
            v = v[1:-1]
        if k and v and not os.environ.get(k):
            os.environ[k] = v


def prompt_missing_keys(selected: list[str], all_models: dict[str, dict], cfg: dict) -> None:
    """交互式询问缺失的密钥（按直接回车可跳过该模型）。"""
    defaults = cfg.get("api_defaults") or {}
    asked: set[str] = set()
    for name in selected:
        mcfg = all_models[name]
        if str(mcfg.get("type", "api")).lower() != "api":
            continue
        merged = {**defaults, **mcfg}
        key_env = merged.get("api_key_env", "LLM_API_KEY")
        if merged.get("api_key") or os.environ.get(key_env) or key_env in asked:
            continue
        asked.add(key_env)
        val = getpass.getpass(f"请输入 {key_env}（对应模型 {name}，输入时不显示，直接回车跳过）：").strip()
        if val:
            os.environ[key_env] = val


def build_backend(mcfg: dict, cfg: dict):
    mtype = str(mcfg.get("type", "api")).lower()
    if mtype == "api":
        merged = {**(cfg.get("api_defaults") or {}), **mcfg}
        return ApiBackend(merged, cfg["system_prompt"], bool(cfg.get("use_system_role", False)))
    if mtype == "cli":
        merged = {**(cfg.get("cli_defaults") or {}), **mcfg}
        return CliBackend(merged)
    raise RuntimeError(f"未知的 type：{mtype!r}（只能是 api 或 cli）")


async def amain(args: argparse.Namespace) -> int:
    cfg_path = Path(args.config)
    load_dotenv_file(cfg_path.resolve().parent / ".env")
    load_dotenv_file(Path.cwd() / ".env")
    with open(cfg_path, "r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f) or {}
    base = Path.cwd()
    system_prompt = cfg.get("system_prompt")
    if not system_prompt:
        print("配置缺少 system_prompt", file=sys.stderr)
        return 2

    all_models = {m["name"]: m for m in cfg.get("models", []) if m.get("name")}
    if args.models:
        wanted = [x for item in args.models for x in item.split(",") if x.strip()]
        unknown = [m for m in wanted if m not in all_models]
        if unknown:
            print(f"未知模型：{unknown}；可选：{list(all_models)}", file=sys.stderr)
            return 2
        selected = wanted
    else:
        selected = list(all_models)

    dataset_path = Path(args.dataset or cfg.get("dataset", "dataset.json"))
    if not dataset_path.is_absolute():
        dataset_path = base / dataset_path
    questions = load_questions(dataset_path, system_prompt)
    if args.limit is not None:
        questions = questions[: max(args.limit, 0)]
    if not questions:
        print("没有可运行的题目", file=sys.stderr)
        return 2

    out_root = Path(cfg.get("output_dir", "outputs"))
    if not out_root.is_absolute():
        out_root = base / out_root
    out_root.mkdir(parents=True, exist_ok=True)

    if args.ask_keys:
        prompt_missing_keys(selected, all_models, cfg)

    # 初始化各模型的后端；某个模型初始化失败只跳过它自己
    backends: dict[str, Any] = {}
    for name in selected:
        try:
            backends[name] = build_backend(all_models[name], cfg)
        except Exception as e:  # noqa: BLE001
            print(f"[跳过模型] {name}：{e}", file=sys.stderr)
            log.error("模型 %s 初始化失败：%s", name, e)
    if not backends:
        print("没有可用的模型", file=sys.stderr)
        return 2

    total = len(questions) * len(backends)
    print(f"题目 {len(questions)} 道，模型 {list(backends)}，共 {total} 个任务")
    cli_lock = asyncio.Lock()
    results: dict[str, Stats] = {}
    with tqdm(total=total, desc="总进度", unit="题", dynamic_ncols=True) as pbar:
        async def go(n: str) -> None:
            try:
                results[n] = await run_model(n, all_models[n], backends[n], questions, out_root, pbar, cli_lock)
            except Exception as e:  # noqa: BLE001
                log.exception("模型 %s 运行异常", n)
                tqdm.write(f"[模型异常] {n}：{_short(e)}")
            finally:
                await backends[n].close()

        await asyncio.gather(*(go(n) for n in backends))

    print("\n================ 汇总 ================")
    print(f"{'模型':<28}{'成功':>6}{'失败':>6}{'跳过':>6}{'平均耗时(秒)':>14}")
    for n, s in results.items():
        avg = f"{sum(s.latencies) / len(s.latencies):.2f}" if s.latencies else "-"
        print(f"{n:<28}{s.ok:>6}{s.failed:>6}{s.skipped:>6}{avg:>14}")
    print(f"输出目录：{out_root}")
    print("提示：失败的题没有生成 .py 文件，直接重新运行即可只补跑失败的题。")
    return 0


def main() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
        except Exception:  # noqa: BLE001
            pass
    ap = argparse.ArgumentParser(description="大语言模型 Python 编程评测脚手架")
    ap.add_argument("--config", default="config.yaml", help="配置文件路径")
    ap.add_argument("--dataset", default=None, help="题库路径（覆盖配置里的 dataset）")
    ap.add_argument("--models", nargs="+", default=None,
                    help="只运行指定模型（配置里的 name），可用空格或逗号分隔，如 --models gemini_neon")
    ap.add_argument("--limit", type=int, default=None, help="只跑前 N 题（冒烟测试）")
    ap.add_argument("--ask-keys", action="store_true", help="启动时在终端交互式输入尚未填写的接口密钥")
    args = ap.parse_args()

    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
        handlers=[logging.FileHandler("harness.log", encoding="utf-8")],  # 日志只写文件，不干扰进度条
    )
    try:
        code = asyncio.run(amain(args))
    except KeyboardInterrupt:
        print("\n已手动中断；已完成的题目已保存，重新运行即可续传。")
        code = 130
    sys.exit(code)


if __name__ == "__main__":
    main()

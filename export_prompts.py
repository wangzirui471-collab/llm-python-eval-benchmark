# -*- coding: utf-8 -*-
"""
人工分发题目包导出脚本：
1. 读取 config.yaml 中的统一系统指令与 dataset.json 的 40 道题；
2. 按 run_harness.py 完全相同的规则拼接每道题的完整提示词（含系统前缀与 BugFix 的 buggy_code）；
3. 输出到 发题与收卷/ 目录：
   - 题目/<题号>.txt：每题一份，内容即完整提示词，可直接整段粘贴给模型；
   - 全部题目.md：40 题汇总版（四反引号包裹，便于整页复制）；
   - 题目清单.md：题号、类别、难度、标题、入口函数索引；
   - 收卷说明.md：答卷回收格式与判分流程。

用法：python export_prompts.py
"""
from __future__ import annotations

import json
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent
OUT_DIR = ROOT / "发题与收卷"

CATEGORY_ORDER = ["Algorithm", "BugFix", "Engineering", "Adversarial"]
CATEGORY_LABEL = {
    "Algorithm": "算法推理",
    "BugFix": "缺陷修复",
    "Engineering": "工程实践",
    "Adversarial": "对抗专题",
}
DIFFICULTY_LABEL = {"Hard": "困难（Hard）", "Extreme": "极难（Extreme）"}

MODEL_NAMES = [
    ("gpt_6_3_astra_max", "GPT-6.3 Astra（最高推理）"),
    ("deepseek_v4_1_flash_1214_max", "DeepSeek-V4.1-Flash-1214（最高推理）"),
    ("minimax_m4_max", "MiniMax-M4（最高推理）"),
    ("gemini_4_neon_xhigh", "Gemini 4 Neon（极高推理）"),
]


def load_config() -> dict:
    with open(ROOT / "config.yaml", "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def load_dataset() -> list[dict]:
    with open(ROOT / "dataset.json", "r", encoding="utf-8-sig") as f:
        return json.load(f)


def build_task_text(item: dict) -> str:
    """与 run_harness.build_task_text 完全一致：题干 + 可选的 buggy_code。"""
    text = str(item["prompt"]).strip()
    buggy = item.get("buggy_code")
    if buggy is not None and str(buggy).strip():
        text += ("\n\n以下是存在缺陷的代码（buggy_code），请修复后给出完整的可运行代码：\n```python\n"
                 + str(buggy).strip("\n") + "\n```")
    return text


def main() -> int:
    cfg = load_config()
    system_prompt = str(cfg["system_prompt"]).strip()
    dataset = load_dataset()

    q_dir = OUT_DIR / "题目"
    q_dir.mkdir(parents=True, exist_ok=True)

    ordered = sorted(dataset, key=lambda q: (CATEGORY_ORDER.index(q["category"]), q["id"]))
    index_rows = []
    combined = ["# 全部题目（40 题）", "",
                "> 每道题下方的文本块就是发给模型的**完整提示词**（已包含统一系统指令前缀）。",
                "> 建议每题单独开一个新对话，避免串题。", ""]
    for q in ordered:
        qid = q["id"]
        full_prompt = f"{system_prompt}\n\n{build_task_text(q)}"
        (q_dir / f"{qid}.txt").write_text(full_prompt, encoding="utf-8")

        index_rows.append(
            f"| {qid} | {CATEGORY_LABEL[q['category']]} | {DIFFICULTY_LABEL[q['difficulty']]} | {q['title']} | `{q['entry_point']}` |"
        )
        combined.append(f"## {qid}　{q['title']}（{CATEGORY_LABEL[q['category']]} · {DIFFICULTY_LABEL[q['difficulty']]}）")
        combined.append("")
        combined.append("````text")
        combined.append(full_prompt)
        combined.append("````")
        combined.append("")

    (OUT_DIR / "全部题目.md").write_text("\n".join(combined), encoding="utf-8")

    index_md = [
        "# 题目清单（40 题）",
        "",
        "> 每题完整提示词见 `题目/<题号>.txt`；全部题目汇总见 `全部题目.md`。",
        "> 题库总体为每类 10 题（4 道 Hard + 6 道 Extreme），共 40 题。",
        "",
        "| 题号 | 类别 | 难度 | 题目 | 入口函数 |",
        "|---|---|---|---|---|",
        *index_rows,
        "",
    ]
    (OUT_DIR / "题目清单.md").write_text("\n".join(index_md), encoding="utf-8")

    models_md = "\n".join(f"  - `{mid}`：{label}" for mid, label in MODEL_NAMES)
    guide = f"""# 收卷说明

## 一、发题
- 每道题的完整提示词位于 `题目/<题号>.txt`（共 40 题），直接整段复制给模型即可；系统指令前缀已包含在内。
- 建议：**一题一个新对话**，同一模型不要在同一对话里连续做多题，避免上下文串题；不要给模型任何额外提示或测试代码。

## 二、答卷回收格式
每个模型的回答按下面的目录结构放（或直接在聊天里按「模型名 + 题号 + 代码」发给我）：

```
答卷/
  gpt_6_3_astra_max/
    ALG_01.py
    ALG_02.py
    ...
  deepseek_v4_1_flash_1214_max/
    ...
  minimax_m4_max/
    ...
  gemini_4_neon_xhigh/
    ...
```

模型目录名固定使用：
{models_md}

- 每题为完整可运行的 Python 代码；若模型附带了说明文字或 Markdown 代码块，原样发我也行，我会自动提取代码。
- 模型拒答、报错或输出为空时，把原文发我，会记为「调用失败 / 未作答」，不影响其他题目。
- 允许只发部分模型或部分题目，我会按已收到的部分统计。

## 三、判分方式
- 收到答卷后，我会把代码写入 `outputs/<模型>/<题号>.py`，执行本项目的三阶段隔离判分：语法 → 常规用例 → 极端边界 → 大规模压测（2 秒红线），并自动归因失败类型。
- 判分完成后运行 `python eval_scorer.py` 刷新汇总，再 `python export_static_site.py --rescore` 更新论文展示站点。
- 判分一律使用题库中的 `test_code` 客观执行，不靠主观印象；必要时我会对具体错题给出逐行错误分析。

## 四、最小干扰发题规范（控制变量）
1. **一题一个新会话**：发题前清空/新建对话，上下文里不要有其他题目或历史回答。
2. **只发 `<题号>.txt` 全文**：不加任何额外提示、示例、算法暗示、鼓励语，也不要改写或概括题面；系统指令前缀已在文件内。
3. **统一推理档位**：同一模型全程使用同一版本与最高推理档位，中途不要切换模型或档位。
4. **不泄露评测信息**：不要提及测试代码、参考答案、其他模型或其他题目。
5. **输出被截断时只回复「继续」**：不补充新信息、不追问格式。
6. **原样保存回答**：拒绝、报错、空输出、带解释文字的回答都保留，不要人工挑选或改写。
7. **建议同题重复 3 次**：多次结果一并交回，用于估计随机波动；至少交 1 次也能判分。
8. **同日同环境**：四款模型尽量在同一天、同一网络与同一界面模式下完成，减少时间与入口差异。
"""
    (OUT_DIR / "收卷说明.md").write_text(guide, encoding="utf-8")

    print(f"已导出 {len(ordered)} 道题到 {OUT_DIR}")
    for name in ("题目清单.md", "全部题目.md", "收卷说明.md"):
        print("  -", (OUT_DIR / name).relative_to(ROOT).as_posix())
    print("  - 题目/（40 个 .txt）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

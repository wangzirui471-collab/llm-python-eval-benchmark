# change_log.md

## 0. 修订基线与冻结声明

- 修订日期：2026-12-17
- 工程路径：`C:\Users\21203\orca\workspaces\主流大语言模型 Python 编程能力多维自动化评测研究\论文`
- 修订分支：`submission-v1.0`（基于 `a37b0b1`，原工作分支为 `wangzirui471-collab/论文`）
- 冻结清单：`submission_revision/frozen_manifest_sha256.csv`、`submission_revision/frozen_questions_40.csv`、`submission_revision/frozen_manifest_summary.json`
- 冻结备份：`C:\Users\21203\Desktop\论文V1.0冻结备份_20261217.zip`（867 个文件，约 19.86 MB，排除 `.env`、`.git` 与缓存）
- 修订前论文基线副本：`submission_revision/baseline/paper_final.md`、`paper_final.docx`、`paper_final.pdf`、`paper_QA_report.txt`
- 冻结范围（本轮全程未修改）：`dataset.json`、`sources.md`、`outputs/` 下全部 8 模型 × 40 题 = 320 份 `.py` 作答、`meta.json`、`raw/` 原始响应、`outputs/eval_summary.json`、`model_times.json`、`harness.log`、`config.yaml`、`dataset_src/`。
- 冻结校验结果：476 个不可变文件（4 个分组）SHA256 全部一致，缺失 0、变更 0（见 `submission_revision/data/freeze_verification_post.json`）。

## 1. 论文修订（`paper_final.md` → `paper_final_revised.docx` / `paper_final_revised.pdf`）

### 1.1 公式与评分体系（第 3.4 节，PDF/Word 第 5 页）

- 核对 Word 原生 OMML 公式对象：修订版 docx 中仍有 2 个 `m:oMath`、10 个 `m:sSub`，文字顺序分别为 `E i = T min T i × 100` 与 `S i = 0.20 A i + 0.20 B i + 0.20 G i + 0.20 V i + 0.12 R i + 0.08 E i`。
- 显式补齐公式（1）（2）全部变量定义：
  - `A_i、B_i、G_i、V_i`：四类题型（各 10 题）的 Pass@1（%）；
  - `P_edge,i、P_perf,i` 与 `R_i=(P_edge,i+P_perf,i)/2`；
  - `C_i` 为整轮计分用时，`T_i=C_i/40`，`T_min=min_j T_j`；
  - 式（2）权重之和 `0.20+0.20+0.20+0.20+0.12+0.08=1.00`；
  - 中间量 `R_i、E_i` 不预先舍入，仅最终 `S_i` 保留 2 位小数，与 `analyze_paper_data.py` 实现一致。
- 明确 DeepSeek `C_i=2035.06 s` 为**估算值（非完整 40 题实测）**，原 6300 s 网关会话跨度保留追溯。
- Word 导出 PDF 第 5 页实际核验：两条公式及编号（1）（2）完整可见；Chromium 备用渲染同样可见。

### 1.2 数据矛盾与措辞修正

- **问题 A（DeepSeek 耗时）**：在 3.1、3.4、4.1、表 2 表注、4.5 中将 2035.06 s 明确标注为“估算值，非完整 40 题实测”；保留原始 6300 s 与逐题 meta 均值 242.74 s。4.3 新增“不依赖时间的排名”敏感性分析：取消效率维后 GPT、Gemini、MiniMax 仍为前三（100.00/97.50/95.00），Kimi、Hunyuan、DeepSeek 同为 92.50 并列，GLM 与 Step 同为 87.50 并列；DeepSeek 的估算用时只影响效率维与综合得分（88.02），不影响其 37/40 位置。
- **问题 B（重试次数）**：原文“共 3 题出现重试”与原始 meta 不符。已改为“逐题 attempts=2 的记录共涉及 5 题（GPT：ENG_08 1 题；DeepSeek：BUG_02、BUG_05、BUG_08、ENG_07 4 题）”，并补充说明：该计数仅统计成功阶段内部 API 重试；`harness.log` 另记录 DeepSeek 后 29 题直连 402/401 失败后改经 OpenCode Go 网关的整批重跑，两类口径不同。
- **问题 C（BUG_08 16000 节点）**：明确写出参考解、GPT-6.3 Astra、Step-5 在 16000 节点成功完成（中位耗时 0.0914/0.0454/0.0722 s），6 个失败模型 time 模式 3 次重复全部超时（>15 s）；在 8000 节点，DeepSeek、Gemini、MiniMax、Kimi、Hunyuan 这 5 个模型 3/3 次完成（8.55～16.01 s），GLM-5.4 仅 1/3 次在 20 s 内完成（17.90 s），另 2 次超过 20 s。
- **问题 D（内存指标）**：在 3.3、3.4、4.2 明确 `tracemalloc` 为 Python 对象分配跟踪峰值，**不是整个进程的 RSS 或系统物理内存占用**；4000 节点各实现峰值为 0.52～3.03 MB，不低于/不超 24 MB 红线判定结论不变。
- **问题 E（Token 数据）**：4.5 明确区分 2 个模型的实测 Token（GPT 174,966；DeepSeek 751,385）与其余 6 个模型的预测值（输入按同题双模型均值 52,196、输出按 `tiktoken cl100k_base` 对最终代码计数；可见口径下限；亦可按 GPT 倍率 3.70× 参考折算）。预测值不冒充实测，且说明不进入评分。
- 修正 4.4 中原始响应文件数量：由错误的“共 80 个 raw 文件”改为 **120 个（GPT 40 个 + DeepSeek 80 个）**。
- 修正 4.1 中 DeepSeek 效率得分旧值“约 10.0”为 **约 30.9**（基于估算用时）。
- 修正 DeepSeek 综合得分说明：由 6300 s 口径的 86.35 调整为 88.02。
- 语言规范化：将“国产模型各有偏科”等主观措辞改为“其余模型在不同题型上表现不均衡”；将“性能测试能有效区分算法复杂度”限定为“在该题上能区分算法复杂度”；结论改为强调功能正确性、复杂度、稳定性与效率的多维差异，不宣称确定性优劣。

### 1.3 统计方法表述补充

- 3.4 明确 Bootstrap 对全部模型使用**同一组重抽样题目索引**，保留 8×40 模型-题目配对结构；效率维 `E` 为整轮汇总不随题重抽样。
- 4.3 补充统计显著性与实际差异的区分，并明确：
  - 按通过率：GPT-6.3 Astra 独占第 1 概率 63.9%、并列/独占第 1 概率 100%；
  - 按综合得分：GPT 与 Gemini 独占第 1 概率 54.0%/46.0%，合计 100%，未出现并列第 1；不混淆“独占第 1”与“并列第 1”。
- 新增不依赖效率指标（时间）的类别通过率/总体通过率排名敏感性总结。

### 1.4 实验环境补充（新增 3.5 节）

- 新增可复核环境：Windows 11 家庭版中文版 10.0.26300（64 位）、AMD Ryzen 7 7840H（8 核 16 线程）、物理内存 16,312,553,472 字节（约 16 GB）、Python 3.12.5；NumPy 2.5.5、Matplotlib 3.11.2、Pillow 13.0.0、PyYAML 6.0.5、tiktoken 0.14.0、python-docx 1.2.0、PyMuPDF 2.2、Playwright 1.66.0、Pylint 4.2.0、Mypy 2.4.1、Bandit 1.9.4。
- 写明判分器配置：单题子进程超时 8 s；性能测试最多 3 次、至少 2 次通过、单次超 2.5 s 提前终止；时间红线 0.5～1.2 s；tracemalloc 上限 16～32 MB；API 并发 3、Gemini CLI 并发 1。
- 诚实标注：原始实验日志未记录运行时 CPU/内存快照，上述为 2026-12-17 复核主机实测值，原始运行环境硬件记录仍待补充；判分器无独立版本号，以冻结脚本哈希追溯。

### 1.5 摘要与结论

- 摘要完整性复核：包含研究目的、40 题 × 8 模型 × 320 份作答设计、四阶段判分与六维评分、主要结果、统计不确定性、证据与隔离边界，未添加无数据支持的结论。
- 结论修改：避免绝对化排名与确定性优势表述；明确 Holm 校正后无模型对显著、排名受单题和权重影响，强调功能正确性/复杂度/稳定性/效率差异；将 16000 节点结果限定为参考解与 GPT/Step 成功、6 个失败模型超时。
- 保留作者单位与个人信息占位符（未获真实资料，不编造）；保留作者简介原始占位文本，待补充。

## 2. 脚本与分析改动（不涉及冻结数据）

| 文件 | 修改内容 | 对冻结数据/结果的影响 |
| :--- | :--- | :--- |
| `analyze_stats.py` | 清理无效空循环；在 `stats_analysis.json` 增加 `bootstrap.paired_by_question=true` 与设计说明；报告 05 增加“按综合得分并列/独占第 1”列 | 统计数值与重算结果一致，仅补充元数据与呈现，不修改冻结数据 |
| `build_paper_docx.py` | 表格行段设置 `keep_with_next`（除末行）避免 Word 表格跨页拆散；验收脚本证据链项改为“API/CLI 调用口径”检查；输出目标可由包装脚本重定向 | 只影响排版与验收；不修改原始数据 |
| `build_paper_pdf.py` | 支持通过环境变量 `PAPER_MD_PATH`、`PAPER_PDF_OUT`、`PAPER_HTML_OUT` 输出修订版 | 不改原始默认行为；用于备用 Chromium 渲染 |
| `submission_revision/build_revised.py` | 新增：调用 docx 构建并生成 `paper_final_revised.docx` 与验收报告 | 只读论文/图表，输出新版本文件 |
| `submission_revision/freeze_audit.py`、`verify_freeze.py` | 新增：冻结清单、逐题哈希、备份与冻结一致性校验 | 只读数据，校验不可变文件 |
| `submission_revision/verify_stats_independent.py` | 新增：45 项独立统计复核（Wilson/McNemar/Holm/Cochran Q/Bootstrap 配对/权重/LOO/论文数字） | 只读冻结数据，45/45 通过 |
| `submission_revision/audit_consistency.py` | 新增：161 项论文表格与数据一致性检查 | 只读，161/161 通过 |
| `submission_revision/export_word_pdf.vbs` | 新增：通过 Word 16.0 导出修订版 PDF | 只读修订版 docx，输出 PDF |
| `reports/05_统计分析与稳健性报告.md`、`reports/data/stats_analysis.json` | 随 `analyze_stats.py` 重新生成 | 派生统计报告，非冻结原始实验数据 |

## 3. 新增交付物

- `paper_final_revised.docx`（Word 排版修订稿，3,354,359 字节）
- `paper_final_revised.pdf`（由修订版 docx 经 Microsoft Word 16.0 导出，15 页，1,664,957 字节）
- `submission_revision/paper_final_revised_QA_report.txt`（修订版自动验收 PASS）
- `submission_revision/frozen_manifest_sha256.csv`、`frozen_questions_40.csv`、`frozen_manifest_summary.json`、`data/freeze_verification_post.json`
- `submission_revision/data/environment_snapshot.json`、`stats_independent_check.json`、`audit_consistency.json`
- `audit_report.md`、`reproducibility_report.md`、本文件 `change_log.md`

## 4. 未改动项与未完成项

- **未改动**：`dataset.json`、320 份模型作答、`meta.json`/`raw/`、`harness.log`、`outputs/eval_summary.json`、`model_times.json`、`config.yaml`、`dataset_src/`（冻结校验 476 文件全部一致）；未调用任何付费 API；未增加或修改任何题目/测试/时间阈值。
- **待补充/限制**：原始运行环境硬件快照；6 个模型逐题原始日志与实测 Token（现为预测并标注）；其余 11 题弱性能断言未修改（按要求保留原始测试并在局限中说明）；Docker 沙箱因本机无 Docker 未实现。

## 5. 2026-12-18 / 2026-12-20 同步更正记录

- **Cochran Q 配对检验修正**：原 `analyze_stats.py`、`submission_revision/verify_stats_independent.py` 及旧版报告/成稿颠倒了配对单位（40 题）与组别（8 模型），导致误算值 56.55。2026-12-18 线上旧稿网页 `docs/paper_final_revised.html` 先行更正，2026-12-20 全仓统计脚本、审计/验收报告、旧版论文成稿（`.md`/`.docx`/`.pdf`）及独立复核脚本同步修正。正确结果为 Cochran Q = 11.1481（df = 7，卡方近似 p ≈ 0.1323，题内精确置换 p = 0.1424），在 0.05 显著性水平下未检出组间总体差异（这不代表各组等效）。
- **作者单位与简介占位符替换**：同步将 `docs/paper_final_revised.html`、`paper_final.md` 及重新生成的 `.docx`/`.pdf` 中的中英文单位占位符和作者简介占位符替换为已确认的实名信息（广州华立学院计算机工程学院，广东 广州 511325；未编造出生年份与籍贯，不含手机号）。
- **首页与展示站口径衔接**：更新 `README.md` 与 `docs/index.html` 调用方式提示，明确其余 6 组模型的调用方式与思考档位标注来自整轮实验人工登记，未留存逐题原始调用日志；严格投稿论文采取保守证据口径，仅对留存逐题日志的 2 组做接口级核验。

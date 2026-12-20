# audit_report.md

## 1. 审查结论摘要

- **冻结数据完整性：通过。** 40 题题库、8 模型 × 40 题 = 320 份作答、逐题 meta/raw、`harness.log`、`outputs/eval_summary.json`、`model_times.json`、`config.yaml`、`dataset_src/` 等 **476 个不可变文件**在修订前后 SHA256 完全一致，缺失 0、变更 0。
- **付费调用：0 次。** 本轮未调用任何模型 API、未消耗额度、未发起付费请求，仅使用本地已有数据和本地 Python/Word 工具。
- **论文修订：已完成。** 生成 `paper_final_revised.docx` 与由 Word 16.0 直接导出的 `paper_final_revised.pdf`（15 页）；修订版 docx 自动验收 **PASS**；论文与数据一致性检查 **161/161 通过**；统计独立复核 **45/45 通过**。
- **公式：已核验恢复。** Word 文档中存在 2 个原生 OMML 公式对象（10 个下标结构），Word 导出 PDF 第 5 页可清晰显示公式 (1)(2)；公式、变量定义、权重和归一化与 `analyze_paper_data.py` 完全一致。
- **状态约定**：已完成并验证 / 已修改但待验证 / 需要补充实验 / 缺少原始证据 / 受环境或权限限制无法完成。

## 2. 冻结与可追溯性

| 校验项 | 值/结果 |
| :--- | :--- |
| `dataset.json` SHA256 | `5f491b51bea377242d9f7811f3e49abfee2e5afcdbeb2e96160cdb142f0136b1` |
| `outputs/eval_summary.json` SHA256 | `ac4c0c6b94a48ed9c3f152222e974f0681f6951cdbd6e26f0bb2f2ab41f28e25` |
| `model_times.json` SHA256 | `1d6b34f67245c583c0c8b51f48f56a3eddc96a1613854572d19ebb8454fd3f78` |
| `config.yaml` SHA256 | `b9ca5047bfec2c354d5c81abbbbf12da1d699d174349dad6eff85887c5d0ea9f` |
| `harness.log` SHA256 | `1b1650216568bf8c8123dd38c392e2185f0242730e8c30cd7d9bec7df6491d9e` |
| 题目数 | 40（每类 10 题；4 Hard + 6 Extreme/类） |
| 模型数 × 作答数 | 8 × 40 = 320（全部 `.py` 存在、无缺失） |
| 冻结清单文件 | `submission_revision/frozen_manifest_sha256.csv`（502 行：不可变 476 + 脚本 11 + 论文基线 4 + 图表基线 11） |
| 逐题哈希清单 | `submission_revision/frozen_questions_40.csv`（题目/测试/参考解 SHA256） |
| 冻结校验结果 | `submission_revision/data/freeze_verification_post.json`：checked=476，missing=0，mismatch=0，all_frozen_files_intact=true |
| 修订前备份 | `C:\Users\21203\Desktop\论文V1.0冻结备份_20261217.zip`（867 文件，19.86 MB，已排除 `.env`、`.git`） |

说明：原始 `paper_final.md` 是论文源稿而非实验数据，本轮按任务要求修订；其修订前副本保存在 `submission_revision/baseline/`。原始实验数据文件未被覆盖。

## 3. 实验数据矛盾核查（问题 A–E）

### 问题 A：DeepSeek 耗时（已完成并验证，估算标记明确）

- 原始记录：逐题 `meta.json` 40 条，`latency_s` 合计 9709.75 s、均值 242.74 s。`harness.log` 显示端点计数 `api.deepseek.com` 69 次、`opencode.ai` 29 次、`api.openai.com` 41 次；DeepSeek 前 11 题（ALG_01–ALG_10、BUG_01）经官方 `api.deepseek.com` 直连成功，10:38:25–10:47:45 活动跨度 559.641 s（前 11 题 latency 均值 81.72 s、中位 39.01 s）；其余 29 题直连遭遇 402/401 失败后，自 11:34:06 起经 OpenCode Go 网关完成，后 29 题 latency 均值 303.82 s，原始三段会话跨度合计 6300 s。
- 依据用户要求与前 11 题直接 API 活动跨度外推 40 题：`559.641 / 11 × 40 = 2035.06 s`（33 分 55 秒，50.88 s/题）。论文、表注与报告均明确写为**估算值（非完整 40 题实测）**；原始 6300 s 与 242.74 s 保留追溯；此前人工写入的 2203 s 低于并发下界 3236.58 s 且无原始依据，已废弃。
- 该估算只影响六维中的效率维 E（DeepSeek E=30.91）及综合得分（86.35→88.02，仍列第 6）；4.3 已补充不依赖效率维的排名敏感性：按四类等权通过率，GPT 100.00、Gemini 97.50、MiniMax 95.00，Kimi/Hunyuan/DeepSeek 并列 92.50，GLM/Step 并列 87.50；按总体通过率同样为 40/40、39/40、38/40、三个 37/40、两个 35/40。DeepSeek 不考虑时间仍为并列第 4–6 位的 37/40。
- 注意：`model_times.json` 的 `total_time_s=2035` 为整数舍入，精确推算在 `estimated_total_time_s=2035.06` 与 `eval_summary.json` 中，二者相差 0.06 s（对 E 影响约 0.0005 分，不改变结果）；因该文件已冻结，保留现状并在审计中披露，不擅自修改。

### 问题 B：重试次数（已发现矛盾并修正）

- 原始数据：GPT 逐题 `meta.json` attempts 分布 `{1:39, 2:1}`（ENG_08 为 1 题 attempts=2）；DeepSeek 分布 `{1:36, 2:4}`（BUG_02、BUG_05、BUG_08、ENG_07 共 4 题 attempts=2）。合计 **5 题 attempts=2**，不是原稿所写“共 3 题出现重试”。
- 已在论文 3.1 修正为“逐题 attempts=2 记录共涉及 5 题（GPT 的 ENG_08 1 题；DeepSeek 的 BUG_02、BUG_05、BUG_08、ENG_07 4 题）”，并说明：`attempts` 仅统计成功阶段内部 API 重试；`harness.log` 另记录 DeepSeek 后 29 题直连 402/401 失败后改经 OpenCode Go 的整批重跑，以及 GPT 首题 reasoning_effort 参数错误后的重跑，后两类不在 `attempts` 字段中，不能混为一谈。

### 问题 C：BUG_08 16000 节点实验表述（已核对日志修正）

- 数据来源：`reports/data/bug08_experiment.json`、`bug08_experiment_summary.csv`（9 个实现 × 7 规模 × 3 重复 × time/memory 模式，time 模式 16000 节点单次上限 15 s，8000 节点上限 20 s；memory 模式 8000/16000 上限 10 s，但该超时由 tracemalloc 放大耗时所致）。
- **16000 节点**：参考解、GPT-6.3 Astra、Step-5 成功完成（3/3 重复，中位耗时 0.0914 s、0.0454 s、0.0722 s，复杂度指数 p≈1.07–1.24）；DeepSeek-V4.1-Flash、Gemini 4 Neon、MiniMax-M4、Kimi K3.1 Pro、Hunyuan 4、GLM-5.4 在 time 模式 3 次重复全部超时（>15 s）。
- **8000 节点**：DeepSeek 8.546 s、Gemini 15.925 s、MiniMax 15.722 s、Kimi 14.586 s、Hunyuan 16.005 s（5 个模型 3/3 次完成，中位 8.55–16.01 s）；GLM-5.4 部分超时（1/3 次在 20 s 内完成，17.899 s；另 2 次超时）。
- 论文 4.2 与 6 结语已按上述事实逐项改写；并去除了“所有16000节点全部超时”对参考解/GPT/Step 的误涵盖，避免与事实矛盾。

### 问题 D：内存指标（已明确 tracemalloc 性质）

- 论文 3.3、3.4、4.2 明确：`tracemalloc` 记录的是 **Python 跟踪的对象分配峰值，不是进程 RSS 或系统物理内存**。
- 4000 节点全部干净完成试验的 tracemalloc 峰值为 0.52～3.03 MB，远低于 24 MB 红线；8000/16000 节点 memory 模式超时是 tracemalloc 放大耗时超过 10 s 上限，不能解释为内存超限。该结论与 `reports/06`、`analyze_bug08.py` 和原始 JSON 一致。

### 问题 E：Token 数据（2 模型实测 + 6 模型预测，明确标注）

- 实测（仅 GPT-6.3 Astra 与 DeepSeek-V4.1-Flash 有逐题 usage）：GPT 输入 52,354、输出 122,612、合计 174,966 Token；DeepSeek 输入 52,043、输出 699,342、合计 751,385 Token（`outputs/*/meta.json`）。
- 预测（其余 6 模型，非实测）：输入逐题取上述两模型 `prompt_tokens` 均值并四舍五入，40 题合计 52,196 Token；输出用 `tiktoken cl100k_base` 对最终作答代码计数（可见代码口径）。预测总 Token（输入+可见输出）：MiniMax-M4 98,445、GLM-5.4 97,724、Hunyuan 4 91,445、Gemini 4 Neon 89,961、Kimi K3.1 Pro 86,365、Step-5 85,632。因不含未记录的隐藏推理 Token，该预测为保守下限；若按 GPT 实测输出/可见输出倍率 3.70 折算，参考总 Token 约 17.6 万–22.3 万。
- 论文 4.5 明确标注“预测（非实测）”、方法与保守下限属性；成本为参数化情景（非厂商报价、非实际账单），且声明仅作辅助分析，不进入六维评分或排名。原始数据中无其他 6 模型 Token 实测记录，**缺少原始证据**的状态未被伪造。

## 4. 评分公式与 Word/PDF 公式审计

### 4.1 代码、配置与公式对应关系

`analyze_paper_data.py` 实现：
- `raw_T[i] = total_time_s[i] / 40.0`；`min_avg_t = min(raw_T)`
- `A/B/G/V` = 四类题目 Pass@1（by_category）；`R = 0.5*edge_rate + 0.5*perf_rate`；`speed E = min_avg_t / avg_t * 100`
- `S_raw = 0.20*A + 0.20*B + 0.20*G + 0.20*V + 0.12*R + 0.08*E`；仅最终 `S` 舍入 2 位
- 权重和 `0.20×4 + 0.12 + 0.08 = 1.00`

论文公式（1）（2）完全一致：
- `E_i = (T_min / T_i) × 100`，`T_min = min_j T_j`，`T_i = C_i / 40`（`C_i` 为整轮计分用时）
- `S_i = 0.20A_i + 0.20B_i + 0.20G_i + 0.20V_i + 0.12R_i + 0.08E_i`
- 修订稿新增式中每个变量（`A_i/B_i/G_i/V_i/P_edge,i/P_perf,i/R_i/C_i/T_i/T_min/E_i/S_i`）定义与中间量不舍入、最终保留 2 位小数的说明；明确 DeepSeek `C_i=2035.06 s` 为估算。

### 4.2 Word 原始文件与导出 PDF 核验

- 用 `zipfile + lxml` 读取 `paper_final_revised.docx` 的 `word/document.xml`：`m:oMath` 2 个、`m:sSub` 10 个；文本序列为：
  - oMath 1：`['E','i','=','T','min','T','i','×','100']`
  - oMath 2：`['S','i','=','0.20','A','i','+ 0.20','B','i','+ 0.20','G','i','+ 0.20','V','i','+ 0.12','R','i','+ 0.08','E','i']`
  - 与公式（1）（2）逐项一致，无缺失项。
- 使用 Microsoft Word 16.0（build 16.0.20625）通过 COM 脚本 `submission_revision/export_word_pdf.vbs` 打开 `paper_final_revised.docx` 并导出 `paper_final_revised.pdf`（15 页）。逐页核验：第 5 页完整显示两条公式及编号 `(1) (2)`（文本抽取与图像渲染均确认）；docx 验收报告 `paper_final_revised_QA_report.txt` 为 **PASS**。
- 本轮还保留 Chromium/Playwright 备用渲染脚本 `build_paper_pdf.py`，确认其渲染的公式同样完整；最终交付 PDF 采用 Word 导出以与 docx 公式对象一致。

## 5. 统计分析复核结果

独立复核脚本 `submission_revision/verify_stats_independent.py`：**45/45 项通过**（`submission_revision/data/stats_independent_check.json`）；`analyze_stats.py` 从冻结 `outputs/eval_summary.json` 重算结果与 `reports/data/stats_analysis.json` 一致。

| 检验/分析 | 复核结果 | 口径与说明 |
| :--- | :--- | :--- |
| 样本矩阵 | 8 模型 × 40 题，298/320 通过（93.1%） | 仅使用冻结 paired 矩阵 |
| Wilson 95% CI | GPT [91.24,100.00]%；Gemini [87.12,99.56]%；MiniMax [83.50,98.62]%；37/40 三模型 [80.14,97.42]%；2 模型 [73.89,94.54]% | 二项 Wilson 公式；独立脚本逐模型核对通过 |
| Cochran Q | Q=11.1481，df=7，卡方近似 p≈0.1323，题内精确置换 p=0.1424 | 以 40 道题为配对单位、8 个模型为组别，在 0.05 显著性水平下未检出组间总体差异（这不代表各组等效）；2026-12-18 线上网页先更正、2026-12-20 全仓脚本与文档同步更正（原误算值 56.55 系颠倒配对单位与组别所致，已更正） |
| 精确 McNemar | 28 对；最小原始 p=0.0625（GPT vs GLM-5.4 / Step-5，不一致对 5/0）；Holm 校正后 0 对显著 | 双侧精确二项 p 与 Holm 步降校正独立重算一致 |
| Bootstrap | B=10,000，seed=20261216；**paired_by_question=true** | 每一轮同一组题目索引同时作用于 8 个模型及类别/边界/性能矩阵，保留模型-题目配对；效率 E 固定 |
| 独占/并列第 1 | 按通过率：GPT 独占 63.9%、并列/独占 100%；按综合得分：GPT 54.0%、Gemini 46.0%（独占=并列/独占合计 100%，无并列） | 报告 05 区分两列，论文相应表述一致 |
| 单题剔除（LOO） | 去掉 BUG_08 后，GPT/Gemini 通过率并列 39/39；综合得分 Gemini 100.00 高于 GPT 98.06 | 独立重算 39 题得分与报告一致 |
| 六种权重情景 | 权重和均=1；得分独立重算与报告一致（基准、六维等权、类别等权+稳健.15+效率.05、效率0、强化稳健、仅类别通过率） | 论文补充不依赖效率排名，DeepSeek 估算时间不改变其 37/40 位置 |
| Dirichlet 扰动 | 局部 Dirichlet(30×w) 与全局 Dirichlet(1,…,1) 各 10,000 次，排名/第 1 概率已报告 | 随机种子 20261217；论文引用的 60.7%/39.3% 与 32.0%/68.0% 与报告一致 |
| 难度/题项/一致性 | Hard 93.75% vs Extreme 92.71%；KR-20=0.462；奇偶折半 -0.098，Spearman-Brown -0.216 | 仅作参考，样本量小，论文已限制解释 |

## 6. 论文版式与一致性检查

- 自动验收：`submission_revision/paper_final_revised_QA_report.txt` 结论 **PASS**；正文 15,711 字符（纯中文 7,300 字），摘要 448 字符（纯中文 249 字），关键词 6，参考文献 31 篇；图 7 张、三线表 3 张、OMML 公式 2 个；首引顺序 1→31；字体中英文分离、页面边距与页脚页码合格。
- `submission_revision/audit_consistency.py`：**161/161 项通过**，逐格核对表 2/表 3（8 模型所有指标与失败题号）、正文数值、统计结果、BUG_08 数值、Token 数值、环境值、参考文献数与公式说明。
- 逐页检查 Word 导出 PDF（15 页）：无空白页；表 1（第 3 页）、表 2（第 7 页）、表 3（第 9 页）均含表题、表体与表注且未被拆到相邻页（已对表格行设置保持同页，修复了修订前 Word 导出版中表 2 表头/表体跨页分离的问题）；图 1–7 编号、图题、引用顺序连续；页码 1–15 连续；公式第 5 页显示完整；无乱码/未解析 Markdown 残留；作者信息占位符按“缺少真实资料”保留。
- 语言：去除“各有偏科”等主观措辞；将统计显著性表述限定为样本题集上的描述，不宣称模型对确定性优劣；结论不按综合得分做绝对排名，强调功能正确性、复杂度、稳定性与效率差异。

## 7. 实验环境核查（只能填写有依据的数据）

| 项目 | 记录值 | 依据/状态 |
| :--- | :--- | :--- |
| 操作系统 | Microsoft Windows 11 家庭版中文版，10.0.26300，64 位 | 复核主机 `Get-CimInstance Win32_OperatingSystem`（2026-12-17 实测）；**原始实验日志未记录运行时 OS 快照，原始环境待补充核对** |
| CPU | AMD Ryzen 7 7840H with Radeon 780M Graphics，8 核 16 逻辑线程 | `Win32_Processor` 实测；同上为复核主机参考 |
| 内存 | 16,312,553,472 字节（约 15.19 GiB / 16 GB） | `Win32_ComputerSystem.TotalPhysicalMemory` 实测 |
| Python | 3.12.5（64-bit，MSC v.1940） | 复核主机实测 |
| 依赖库 | NumPy 2.5.5、Matplotlib 3.11.2、Pillow 13.0.0、PyYAML 6.0.5、tiktoken 0.14.0、python-docx 1.2.0、PyMuPDF 2.2、Playwright 1.66.0、Pylint 4.2.0、Mypy 2.4.1、Bandit 1.9.4 | `importlib.metadata` 实测，记录于 `submission_revision/data/environment_snapshot.json` |
| 文档工具 | Microsoft Word 16.0 build 16.0.20625 | Word COM 版本实测；用于最终 PDF 导出 |
| 判分器配置 | 单题子进程超时 8 s；性能最多 3 次、至少 2 次通过；单次 >2.5 s 提前终止；时间红线 0.5–1.2 s；tracemalloc 16–32 MB；API 并发 3，CLI 并发 1 | `eval_scorer.py`、`config.yaml`、`run_harness.py` 代码核对 |
| 判分器版本 | 无独立语义版本号 | 以冻结脚本 `eval_scorer.py` 的 SHA256（见清单）追溯，论文已说明 |
| 原始运行环境硬件/版本 | **待补充** | 原始 `meta.json`、`harness.log` 未记录 CPU/RAM/OS 快照；不得用当前复核机数据冒充原始运行环境 |

## 8. 未解决项/限制（如实标注）

| 项目 | 状态 | 说明 |
| :--- | :--- | :--- |
| 作者真实单位与简洁实名简介 | **已完成（2026-12-20 同步更新）** | 已替换为广州华立学院计算机工程学院及作者确认的简洁实名简介（不编造出生年份与籍贯，不含手机号），清除全部占位符 |
| 6 个模型的逐题原始调用日志/实测 Token | **缺少原始证据** | 仅有作答 `.py` 与整轮用时注记；Token 为按输入输出量预测并明确标注，不作为实测数据 |
| DeepSeek 完整 40 题真实用时 | **缺少原始实测** | 2035.06 s 是前 11 题直接 API 活动跨度外推估算值，非 40 题直接实测；原始 6300 s 保留追溯；已提供无效率维排名敏感性 |
| 其余 11 题弱性能断言加固/变异测试 | **需要补充实验；本轮按要求不改原始测试** | 仅在局限/未来工作中说明；原始 test_code、性能阈值与参考解全部冻结 |
| Docker 非特权容器级判分沙箱 | **受环境限制无法完成** | 本机无 Docker；论文如实披露独立临时目录子进程隔离边界 |
| 原始运行环境硬件/版本快照 | **待补充** | 当前环境为复核机实测，论文 3.5 节已明确标注 |
| 页数 | 说明 | 修订版 Word PDF 15 页（Word 导出）；Chromium 备用渲染 14 页；如期刊有严格版面字数限制，需按期刊模板进一步压缩（论文已保持双语摘要/31篇参考文献/7图3表） |

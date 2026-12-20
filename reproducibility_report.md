# reproducibility_report.md

## 1. 复现范围与前提

本报告说明如何在**不调用任何付费 API、不修改冻结实验数据**的前提下，复核论文中的统计结果、公式与最终稿件。

- 冻结输入：`dataset.json`、`outputs/`（8 模型 × 40 题 = 320 份 `.py`、逐题 `meta.json`、`raw/`）、`outputs/eval_summary.json`、`model_times.json`、`harness.log`、`config.yaml`、`sources.md`、`dataset_src/`。
- 冻结清单：`submission_revision/frozen_manifest_sha256.csv`（`frozen_*` 组共 476 个文件）、逐题哈希 `submission_revision/frozen_questions_40.csv`。
- 工作目录：项目根目录（PowerShell 下先执行 `$env:PYTHONIOENCODING='utf-8'`，或使用 `python -X utf8`）。
- 环境（复核主机实测）：Windows 11 家庭版中文版 10.0.26300（64 位）、AMD Ryzen 7 7840H（8 核 16 线程）、物理内存约 16 GB（16,312,553,472 字节）、Python 3.12.5；依赖版本见 `submission_revision/data/environment_snapshot.json`。
  - NumPy 2.5.5、Matplotlib 3.11.2、Pillow 13.0.0、PyYAML 6.0.5、tiktoken 0.14.0、python-docx 1.2.0、PyMuPDF 2.2、Playwright 1.66.0、Pylint 4.2.0、Mypy 2.4.1、Bandit 1.9.4、Microsoft Word 16.0 build 16.0.20625。
  - 原始实验日志没有记录运行时 CPU/RAM/OS 快照；上述硬件为 2026-12-17 复核主机实测值，原始运行环境硬件记录待补充。

## 2. 一键复现命令（按顺序）

### 2.1 校验冻结数据未被修改

```powershell
python -X utf8 submission_revision\verify_freeze.py
```

预期输出（关键字段）：

```json
{
  "checked_files": 476,
  "missing_count": 0,
  "mismatch_count": 0,
  "all_frozen_files_intact": true
}
```

结果文件：`submission_revision/data/freeze_verification_post.json`。
说明：`verify_freeze.py` 仅校验 `frozen_experiment`、`frozen_model_answer`、`frozen_raw`、`dataset_src` 四组不可变文件，不修改任何文件。若需重建基线清单，可运行 `submission_revision/freeze_audit.py`（会读取数据并生成新的清单与桌面备份，通常不需要）。

### 2.2 重算六维指标与论文得分

```powershell
python -X utf8 analyze_paper_data.py
```

- 读取冻结的 `outputs/eval_summary.json` 与 `model_times.json`；静态检查若缓存 `paper_figures/static_tools_cache.json` 存在则直接读取（Pylint 4.2/Mypy 2.4/Bandit 1.9 的 320 文件实测缓存）。
- 输出 `paper_figures/paper_metrics.json`；预期综合得分（按 paper rate、同分按 composite 排序的 source model order 见文件）：
  - GPT-6.3 Astra 98.06（原始 S=98.062651）
  - Gemini 4 Neon 97.85（97.850000）
  - MiniMax-M4 89.51（89.510723）
  - Kimi K3.1 Pro 89.15（89.146855）
  - Hunyuan 4 88.68（88.683250）
  - DeepSeek-V4.1-Flash 88.02（88.022654；计分用 2035.06 s 外推估算）
  - GLM-5.4 83.68（83.683269）
  - Step-5 83.63（83.627534）
- 该脚本只写派生指标文件，不修改冻结的 `outputs/eval_summary.json` 或 320 份作答。

### 2.3 重算统计分析与稳健性

```powershell
python -X utf8 analyze_stats.py
```

- 读取冻结的 `outputs/eval_summary.json` 与 `paper_figures/paper_metrics.json`。
- 输出：`reports/05_统计分析与稳健性报告.md` 与 `reports/data/stats_analysis.json`。
- 关键设定：
  - Wilson 95% 区间：`z=1.959963984540054`；
  - McNemar：28 个模型对，双侧精确二项检验 `p=2*Σ_{i<=min(b,c)} C(n,i) 0.5^n`，Holm 步降校正；
  - Cochran Q：以 40 道题为配对单位、8 个模型为组别，df=7，卡方近似 p 由正则化上不完全伽马函数计算，并补充题内精确置换检验；
  - Bootstrap：`np.random.default_rng(20261216)`，B=10,000，**每轮抽取的同一组 40 个题目索引同时用于 8 个模型**（保持配对结构）；效率 E 为整轮汇总值，不随题项重抽样改变；
  - LOO：逐一剔除 1 题，对 39 题重算通过率、类别通过率、边界/性能达标率与综合得分；
  - 六种权重情景（权重和均为 1）：基准 `[.20,.20,.20,.20,.12,.08]`、六维等权 `[1/6]*6`、类别等权+稳健.15+效率.05、不计用时（效率权重 0）、强化稳健性、仅类别通过率 `[.25]*4`；
  - Dirichlet 扰动：局部 `Dirichlet(30×基准权重)` 与全局 `Dirichlet(1,…,1)` 各 10,000 次，种子 20261217。
- 预期关键数字：
  - 总通过 298/320（93.1%）；全通过题 29/40、分歧题 11/40、非通过记录 22 条；
  - Wilson 区间与报告 05 表 1 一致；
  - Cochran Q = 11.1481（df = 7，卡方近似 p ≈ 0.1323，题内精确置换 p = 0.1424），在 0.05 显著性水平下未检出组间总体差异（这不代表各组等效）；2026-12-18 线上网页先更正、2026-12-20 全仓脚本与文档同步更正（原误算值 56.55 系颠倒配对单位与组别所致，已更正）；
  - McNemar 最小原始 p=0.0625（GPT-6.3 Astra vs GLM-5.4 与 Step-5，不一致对 5/0）；Holm 校正后 0 对显著；
  - Bootstrap：按通过率 GPT 独占第 1 63.9%、并列/独占第 1 100%；按综合得分 GPT/Gemini 独占第 1 分别为 54.0%/46.0%（并列=独占，合计 100%）；
  - 六种权重情景与报告 05 第 5 节一致；仅类别通过率（四类各 0.25）得分为 GPT 100.00、Gemini 97.50、MiniMax 95.00、Kimi/Hunyuan/DeepSeek 92.50、GLM/Step 87.50；
  - KR-20=0.462，奇偶折半相关 -0.098，Spearman-Brown -0.216。

### 2.4 独立统计复核（与 `analyze_stats.py` 不同的实现路径）

```powershell
python -X utf8 submission_revision\verify_stats_independent.py
```

- 仅读取冻结数据与报告 JSON；用独立公式重算 Wilson、McNemar 精确 p 与 Holm、Cochran Q、六种权重情景得分、Bootstrap（同样随机种子独立复算通过/综合排名第 1 概率）、LOO（不含 BUG_08 的综合得分与 Gemini 排名）及论文关键数字；
- 结果文件：`submission_revision/data/stats_independent_check.json`；当前应输出 `n_checks=45, n_pass=45, all_pass=true, failed=[]`。

### 2.5 论文全部数字与表格一致性复核

```powershell
python -X utf8 submission_revision\audit_consistency.py
```

- 解析 `paper_final.md` 中的表 2、表 3 与正文数字，逐格对照冻结的 `outputs/eval_summary.json`、`paper_figures/paper_metrics.json`、`reports/data/*.json` 与环境快照；
- 结果文件：`submission_revision/data/audit_consistency.json`；当前应输出 `n_checks=161, n_pass=161, all_pass=true, failed=[]`。

### 2.6 重新生成修订版论文与 PDF

```powershell
python -X utf8 submission_revision\build_revised.py
```

- 生成 `paper_final_revised.docx` 与 `submission_revision/paper_final_revised_QA_report.txt`（预期 PASS）；同时默认用 Chromium 渲染 `paper_final_revised.pdf` 作为备用。
- 若需与 docx 公式对象完全一致的 Word 导出 PDF（本交付采用）：

```powershell
# 1) 复制为纯 ASCII 临时路径，避免 cscript 命令行中文路径编码问题
Copy-Item -Force paper_final_revised.docx "$env:TEMP\opencode\revised_check.docx"
# 2) 用 Word COM 导出（脚本位于 submission_revision/export_word_pdf.vbs）
cscript //nologo submission_revision\export_word_pdf.vbs "$env:TEMP\opencode\revised_check.docx" "$env:TEMP\opencode\word_revised.pdf"
# 3) 覆盖为最终交付 PDF
Copy-Item -Force "$env:TEMP\opencode\word_revised.pdf" paper_final_revised.pdf
```

- Word 导出为 15 页；表 1/2/3 完整不跨页；第 5 页公式 (1)(2) 完整可见；公式对象 XML 见 `audit_report.md` 第 4 节（2 个 `m:oMath`、10 个 `m:sSub`）。
- 论文源稿为 `paper_final.md`；修订前源稿与 docx/pdf 基线在 `submission_revision/baseline/`。

## 3. 公式与统计口径对照（便于人工验算）

| 项目 | 公式/代码 | 本文最终表述 |
| :--- | :--- | :--- |
| 类别维度 | `by_category[Algorithm/BugFix/Engineering/Adversarial]`（每类 10 题 Pass@1，%） | `A_i, B_i, G_i, V_i` |
| 稳健性 | `0.5*edge_rate + 0.5*perf_rate` | `R_i=(P_edge,i+P_perf,i)/2` |
| 效率 | `raw_T=total_time_s/40`；`min_t/raw_T*100` | `E_i=(T_min/T_i)×100`，`T_i=C_i/40`，`T_min=min_j T_j` |
| 综合得分 | `0.20*A+0.20*B+0.20*G+0.20*V+0.12*R+0.08*E`；仅最终保留 2 位 | 式（2）；权重和=1.00；`R_i,E_i` 不预先舍入 |
| DeepSeek 计分用时 | `eval_summary.json` 的 `total_time_s=2035.06`（由 `559.641/11×40` 估算） | 论文中每次均标注“估算值，非完整 40 题实测”；原始 6300 s 追溯 |

## 4. 预期交付文件校验值（SHA256）

| 文件 | 字节数 | SHA256 |
| :--- | ---: | :--- |
| `paper_final_revised.docx` | 3,354,359 | `21431cf8d6506511174a03c43394d395213c01e45c5d2a84b913577937a37f5a` |
| `paper_final_revised.pdf` | 1,664,957 | `0da3643f0ae3527a1fa052dbfa4566c4b0f63c930c7179fc104a576c9c8449eb` |
| `submission_revision/paper_final_revised_QA_report.txt` | 4,648 | `30bc42a75448cb4860e2b0a133a2cbeeb6e2aa812afb70492fb644706d0cf158` |
| 冻结文件清单 `submission_revision/frozen_manifest_sha256.csv` | — | 见 `submission_revision/data/freeze_verification_post.json` |

（重建后的文件字节数/哈希可能因 Word 导出版本或时间戳元数据略有差异；以验收报告与冻结校验 JSON 的当前值为准。）

## 5. 复现限制说明

1. **无付费 API**：整个复核只使用 `outputs/` 已有数据与本地脚本；未调用模型、未消耗额度。
2. **DeepSeek 用时**：`2035.06 s` 是由前 11 题直接 API 活动跨度 `559.641 s × 40/11` 得到的估算，不是完整 40 题直接实测；原始逐题延迟（242.74 s 均值）、原始网关阶段三段会话跨度 6300 s 与逐题 meta 均保留，不覆盖。`model_times.json` 的 `total_time_s=2035` 仅作整数展示，精确值在 `estimated_total_time_s=2035.06` 与 `eval_summary.json` 中。
3. **Token**：仅 GPT 与 DeepSeek 有实测 token 记录；其余 6 模型是预测值（输入 52,196、输出为可见代码 token 33,436–49,298；总 Token 85,632–98,445 为可见口径下限），不得当作实测 usage 使用。
4. **环境**：原始实验日志没有运行时 CPU/内存/OS 快照，论文 3.5 节中给出的硬件值是 2026-12-17 复核主机实测，仅作复现参考；判分器无独立版本号，以其脚本哈希追溯。
5. **Word/PDF**：最终 `paper_final_revised.pdf` 由 Microsoft Word 16.0 COM 从修订版 docx 导出；若使用其他版本 Word 或字体环境，分页与行距可能产生细微差异。Chromium 渲染脚本 `build_paper_pdf.py` 仅作备用对照。
6. **图表**：7 张图表由 `generate_paper_figures.py`、`plot_fig5_heatmap.py`、`plot_fig7_robustness.py` 读取 `paper_metrics.json`/`stats_analysis.json` 生成；图 1 文字与图 3/图 7 数值来自冻结数据和重算指标。重新生成图表只会更新派生 PNG，不触碰冻结实验数据。
7. **静态检查缓存**：`paper_figures/static_tools_cache.json` 保存 Pylint/Mypy/Bandit 对 320 份作答的默认规则实测结果；若删除缓存，重新运行 `analyze_paper_data.py` 会重新调用本地三个静态工具（无需网络/API）。

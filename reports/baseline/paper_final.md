# 主流大语言模型 Python 编程能力多维自动化评测研究

作者：王子睿
作者单位：[请替换为真实学校、学院、省市及邮编]

**摘　要**：针对主流大语言模型代码生成评测中的题目污染、难度饱和与单指标片面问题，构建了面向 Python 代码生成的多维自动化评测体系与方法。题库覆盖算法推理、缺陷修复、工程实践与对抗专题 4 类共 40 道原创高难中文题；全部模型均由本文构建的自动化评测脚手架（Harness）以接口与命令行统一调度，在隔离沙箱中独立完成语法、基础、边界、性能四阶段判分。快照中，两款海外旗舰模型分别以 40/40 与 39/40 居前两位；6 个模型通过 37 题及以上，全部模型语法正确率均为满分。六维百分制、错误归因、用时与静态检查的多维分析表明，失分主要集中于性能红线（以 BUG_08 为代表）与边界条件，研究结果与实测数据可为工程选型与混合编排提供可复现依据。

**关键词**：大语言模型；Python 代码生成；自动化评测；防污染基准；隔离沙箱

**中图分类号**：TP311　　**文献标志码**：A

**A Multi-Dimensional Automated Evaluation of Mainstream Large Language Models in Python Programming**

英文作者：WANG Zirui
英文单位：[Please replace with the real school, college, city, province and postcode]

**Abstract**: To address data contamination, difficulty saturation and single-metric limitations in code-generation evaluation, this paper builds a multi-dimensional automated evaluation system for Python programming. The benchmark contains 40 original high-difficulty Chinese problems in four categories: Algorithm, BugFix, Engineering and Adversarial. All models are uniformly scheduled by the automated evaluation harness built in this paper via API/CLI and scored in isolated sandboxes through four independent stages: syntax, basic, edge and performance. In the December 2026 snapshot, GPT-6.3 Astra ranks first with 40/40, followed by Gemini 4 Neon with 39/40 and an average of 15.72 s per problem; six models pass at least 37 problems, and all models achieve 100% syntax accuracy. Multi-dimensional analysis based on a six-dimensional percentage score, error attribution, time and static checks shows that failures mainly concentrate on the performance red line (typically BUG_08) and boundary conditions. The results provide a reference for model selection and hybrid orchestration.

**Key words**: large language models; Python code generation; automated evaluation; contamination-resistant benchmark; isolated sandbox

## 1 引言

代码生成是大语言模型的重要能力，但可信、可复现的量化评估仍是难题。自 HumanEval[1]、MBPP[2] 提出以来，函数级单元测试成为标准范式；SWE-bench[3]、EvalPlus[4]、MultiPL-E[5] 与 LiveCodeBench[6] 分别面向仓库缺陷修复、增强测试、多语言扩展与动态题库；DS-1000[7]、ClassEval[8]、BigCodeBench[9] 与 RepoBench[10] 进一步覆盖数据科学、类级代码、复合调用与仓库补全；少样本提示[11]、CodeGen[12]、StarCoder[13] 与 GPT-4[14] 推动了代码能力演进，国内也有代码生成智能体与智能测试综述[15-16]。这些工作奠定了“题库—生成—执行—判分”流程，但单一通过率难以刻画工程能力。

早期评测面临数据污染与天花板效应：公开题解存在于预训练语料，经典基准头部分数长期居高，单题权重过大还会放大统计波动。近年虽采用日期切分题库、原创规则组合与更严格校验[4,6,9]，但面向中文长题面、反直觉业务规则、遗留代码静默缺陷、并发与资源红线的综合评测仍然不足。

本文贡献包括三点：一是构建 40 道原创高难中文题的防污染题库，覆盖算法推理、缺陷修复、工程实践与对抗专题，每题给出固定签名、参考解及基础/边界/性能测试并公开出处；二是实现本文评测脚手架，将 API 兼容接口与本地 CLI 非交互调用统一到同一提示词与判分流程，在独立子进程中完成多阶段检测；三是在 8 个模型、320 份真实作答上开展多维实证分析，并公开数据与展示页。

## 2 评测体系与高难防污染数据集设计

### 2.1 数据快照与受测模型

数据采集时间快照为 2026 年 12 月（2026-12-15 核验，12-16 汇总）。所有模型均由本文评测脚手架经标准 API 或本地 CLI 统一调度；API 模型默认请求并发度为 3，Gemini 4 Neon 以本地 CLI 单进程串行调用（并发度 1）。各模型版本标识及后文统一简称如下：GPT-6.3 Astra（API：gpt-6.3-astra，xhigh 高推理档）；Gemini 4 Neon（CLI：gemini-4-neon，默认高推理档）；MiniMax-M4（API：MiniMax-M4）；Kimi K3.1 Pro（API：kimi_k3_1_pro）；Hunyuan 4（API：hunyuan_4）；DeepSeek-V4.1-Flash-1214（API：deepseek-v4.1-flash，规范标识 deepseek/deepseek-v4.1-flash-1214，下文简称 DeepSeek-V4.1-Flash）；GLM-5.4（API：glm_5_4）；Step-5（API：step_5_max）。后文均用简称；除 GPT-6.3 Astra 为 xhigh 档、Gemini 4 Neon 为默认高推理档外，其余模型均采用深度思考模式。时间与 Token 口径：DeepSeek-V4.1-Flash 总用时 36 分 43 秒（平均 55.08 秒/题）；GPT-6.3 Astra 与 DeepSeek-V4.1-Flash 保留逐题 API 延迟与 Token，其余 API 模型仅记整轮用时；Gemini 4 Neon 未采集 Token 与逐题延迟，仅记录整轮总用时 10 分 29 秒。

### 2.2 自动化评测脚手架与控制变量

本文评测脚手架（图 1）负责题库加载、模型调度、作答落盘与隔离判分。run_harness.py 读取 dataset.json 与 config.yaml，每题使用相同中文系统提示词与题面，仅输出可运行纯 Python 代码，遵循函数签名，仅用标准库，禁止读写文件、调用工具或附加解释。API 模型经 OpenAI 兼容接口调用（并发度 3，指数退避重试，流式，600 s 超时），CLI 模型经标准输入非交互调用并设超时；结果写入 outputs/<模型>/<题号>.py 及 meta.json、原始响应。

控制变量上，全部模型共用同一题面、入口签名、输出约束与判分器，单轮零样本，不提供参考解或测试用例，不做多轮自我修复。接口允许时温度设为 0，部分模型拒绝 temperature 或 top_p，实际以默认值运行。eval_scorer.py 在独立临时目录以 python -I 子进程执行四阶段判分；四个判分阶段（语法、基础、边界、性能）独立运行统计、不短路，全部通过才计单题通过。单题判分设 8 s 硬超时；性能阶段最多 3 次、至少 2 次通过且单次超 2.5 s 即终止重试，时间红线 0.5～1.2 s、内存峰值 16～32 MB；表 2 仅按判分优先级归入首个触发的失效阶段。

### 2.3 题库、溯源重构与开源证据链

题库共 40 题，分 Algorithm（算法推理）、BugFix（缺陷修复）、Engineering（工程实践）与 Adversarial（对抗专题）4 类，每类 10 题（4 Hard + 6 Extreme）。BugFix 以 159～215 行高耦合遗留单文件为载体，缺陷为“可运行但边界下算错”的静默问题；Adversarial 覆盖异步公平读写锁、位流解码、IPv4 分片重组与弱引用事件总线等语义。题目均为原创题面、参考解与测试，仅借鉴公开项目缺陷模式并脱敏重写；sources.md 记录 35 条已核验 GitHub 链接，覆盖 31 个开源仓库（2026-12-15 核验）。开源仓库为 https://github.com/wangzirui471-collab/llm-python-eval-benchmark ，展示页为 https://wangzirui471-collab.github.io/llm-python-eval-benchmark/ ，表 1、表 2 与图 1～图 5 可由仓库脚本复现。

### 2.4 六维百分制指标与归一化公式

构造六维百分制评分：四类题型取该类 10 题 Pass@1（%），记为 A、B、G、V；稳健性 R 取边界与性能达标率均值；时间效率 E 定义为整轮端到端吞吐效率，以全部模型中最短平均单题用时为基准逆向归一化，受并发策略与接口限流影响，仅作工程效率参考。中间量 R、E 全程不预先舍入，仅最终 S 保留 2 位小数：

$$
E_i = \frac{T_{\min}}{T_i} \times 100 \tag{1}
$$

其中分母为模型 i 的平均单题用时（总用时 ÷ 40 题，秒），分子为最短平均单题用时。综合得分按式（2）加权：四类题型各 0.20，稳健性 0.12，整轮端到端吞吐效率 0.08：

$$
S_i = 0.20 A_i + 0.20 B_i + 0.20 G_i + 0.20 V_i + 0.12 R_i + 0.08 E_i \tag{2}
$$

该得分不替代 Pass@1；另以默认规则运行 Pylint 4.2、Mypy 2.4、Bandit 1.9，统计每文件平均问题数。

<figure>
<img src="paper_figures/fig1_harness_arch.png" alt="图 1 自动化评测脚手架总体架构">
<figcaption align="center">图 1　自动化评测脚手架总体架构</figcaption>
</figure>

## 3 实验结果与多维实证分析

### 3.1 总体表现与分阶段通过率

8 个模型共 320 份作答，298 份通过全部测试（93.1%），表 1 给出各项指标对比。GPT-6.3 Astra 是唯一 40/40 全通过模型，综合得分 98.06；Gemini 4 Neon 通过 39 题（97.5%），仅 BUG_08 性能测试 3.94 秒超 0.7 秒红线，综合得分 97.85；MiniMax-M4 以 38/40（95.0%）列第三；Kimi K3.1 Pro、Hunyuan 4、DeepSeek-V4.1-Flash 均为 37/40（92.5%）；GLM-5.4 与 Step-5 均为 35/40（87.5%）。

分阶段看，全部模型语法正确率均为 100%，平均基础通过率 98.1%（314/320），边界通过率 96.3%，性能达标率 97.2%，基础编码能力趋同，差距主要在边界、性能与异常处理。四类题型平均通过率分别为 Algorithm 97.5%、BugFix 92.5%、Engineering 91.3%、Adversarial 91.3%，对比见图 2；Hard 与 Extreme 平均通过率为 93.8% 与 92.7%，仅差约 1 个百分点。

<figure>
<img src="paper_figures/fig2_category_pass1.png" alt="图 2 各模型分类 Pass@1 对比">
<figcaption align="center">图 2　各模型分类 Pass@1 对比</figcaption>
</figure>

**表 1　各模型多维评测综合结果对比**

| 模型 | 综合得分 | 综合通过率/% | 算法 | 缺陷 | 工程 | 对抗 | 边界达标率/% | 性能达标率/% | 静态检查（条/文件） | 平均用时/s |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| GPT-6.3 Astra | 98.06 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 | 6.20/1.45/0.10 | 20.75 |
| Gemini 4 Neon | 97.85 | 97.5 | 100.0 | 90.0 | 100.0 | 100.0 | 100.0 | 97.5 | 7.35/1.18/0.00 | 15.72 |
| MiniMax-M4 | 89.51 | 95.0 | 100.0 | 90.0 | 90.0 | 100.0 | 97.5 | 97.5 | 8.78/1.90/0.00 | 69.47 |
| Kimi K3.1 Pro | 89.15 | 92.5 | 90.0 | 90.0 | 90.0 | 100.0 | 100.0 | 92.5 | 7.78/1.62/0.10 | 34.98 |
| Hunyuan 4 | 88.68 | 92.5 | 100.0 | 90.0 | 100.0 | 80.0 | 95.0 | 97.5 | 8.03/1.10/0.03 | 40.15 |
| DeepSeek-V4.1-Flash | 87.83 | 92.5 | 100.0 | 90.0 | 90.0 | 90.0 | 95.0 | 97.5 | 9.15/2.27/0.05 | 55.08 |
| GLM-5.4 | 83.68 | 87.5 | 100.0 | 90.0 | 90.0 | 70.0 | 90.0 | 97.5 | 9.05/0.93/0.03 | 51.70 |
| Step-5 | 83.63 | 87.5 | 90.0 | 100.0 | 70.0 | 90.0 | 92.5 | 97.5 | 14.28/2.77/0.10 | 56.48 |

注：表格按综合 Pass@1 降序、同分按综合得分降序排列；四类题型列为该类 10 题 Pass@1（%）；四个判分阶段（语法、基础、边界、性能）独立运行统计、不短路，表 2 仅按判分优先级归入首个触发的失效阶段；静态检查为 Pylint/Mypy/Bandit 默认规则每文件平均问题数（越低越好）；平均用时 = 整轮总用时 ÷ 40 题（秒）；逐题 Token 与延迟采集口径见 2.1 节。

### 3.2 海外旗舰与国产模型的能力分化

GPT-6.3 Astra 在四类题型、边界与性能维度均为 100%，仅整轮吞吐效率因 20.75 秒/题低于 Gemini 4 Neon，表现最均衡；Gemini 4 Neon 以 15.72 秒/题最快，算法、工程与对抗三类满分，唯一失分来自性能用例。二者仅差 1 道题，效率与复杂度控制更关键。

国产模型偏科明显：Hunyuan 4 算法与工程满分但对抗仅 80%，其中 ADV_07 为运行时异常（TypeError）、ADV_09 为边界条件错误；Kimi K3.1 Pro 对抗 100%，但三题失败全为性能未达标；MiniMax-M4 通过率 95.0% 但耗时 46 分 19 秒；DeepSeek-V4.1-Flash 三题失败分属性能、运行时与边界错误，平均 55.08 秒/题；GLM-5.4 对抗仅 70%，5 题失败中 3 题为边界错误；Step-5 的 BugFix 达 100% 但工程仅 70%，出现 3 道基础断言失败与 1 道运行时错误，代码最短（97.1 行）而 Pylint 告警最高（14.28 条/文件）。图 3 给出六维雷达图对比。

代码风格上，GLM-5.4 注释密度最高（3.68%），DeepSeek-V4.1-Flash 代码最长（186.0 行），GPT-6.3 Astra 的 Pylint 告警最少（6.20 条/文件），Gemini 4 Neon 的 Bandit 问题为 0；静态指标仅作维护成本补充，不能替代判分。

<figure>
<img src="paper_figures/fig3_radar_6dim.png" alt="图 3 六维百分制综合能力对比">
<figcaption align="center">图 3　六维百分制综合能力对比</figcaption>
</figure>

### 3.3 失败用例错因分布

40 题中 29 题被全部模型通过，11 题出现失败，共 22 条记录。按失效阶段归为四类（如图 4 与表 2）：性能红线未达标 8 条（36.4%），其中 BUG_08 占 6 条；边界条件错误 5 条（22.7%）；运行时异常 5 条（22.7%）；基础断言失败 4 条（18.2%），仅出现在 GLM-5.4（ENG_04）与 Step-5（ALG_03、ENG_04、ENG_09）。图 5 为存在分歧的 11 道题×8 模型紧凑热力矩阵，以 ✓/△/✗ 分别表示全部通过、部分通过和未通过，完整矩阵见公开展示页。

<figure>
<img src="paper_figures/fig4_error_dist.png" alt="图 4 失败用例错因分布">
<figcaption align="center">图 4　失败用例错因分布（按未通过题目总数降序，标注占比）</figcaption>
</figure>

**表 2　失败用例四类错因分布统计**

| 模型 | 基础断言失败 | 边界条件错误 | 性能红线未达标 | 运行时异常 | 未通过合计 | 未通过题号 |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| GLM-5.4 | 1 | 3 | 1 | 0 | 5 | BUG_08、ENG_04、ADV_03、ADV_07、ADV_09 |
| Step-5 | 3 | 1 | 0 | 1 | 5 | ALG_03、ENG_04、ENG_05、ENG_09、ADV_07 |
| DeepSeek-V4.1-Flash | 0 | 0 | 1 | 2 | 3 | BUG_08、ENG_04、ADV_08 |
| Hunyuan 4 | 0 | 1 | 1 | 1 | 3 | BUG_08、ADV_07、ADV_09 |
| Kimi K3.1 Pro | 0 | 0 | 3 | 0 | 3 | ALG_08、BUG_08、ENG_09 |
| MiniMax-M4 | 0 | 0 | 1 | 1 | 2 | BUG_08、ENG_02 |
| Gemini 4 Neon | 0 | 0 | 1 | 0 | 1 | BUG_08 |
| GPT-6.3 Astra | 0 | 0 | 0 | 0 | 0 | 无 |

注：每道未通过题仅按判分器优先级最高的首个失效阶段归入一类；占比以该模型未通过总数为分母，在图 4 中以百分比标注。

<figure>
<img src="paper_figures/fig5_web_heatmap.png" alt="图 5 存在分歧的 11 道题通关热力矩阵">
<figcaption align="center">图 5　存在分歧的 11 道题通关热力矩阵（色块与 ✓/△/✗ 符号表示通关状态）</figcaption>
</figure>

### 3.4 典型失败案例剖析

一是 BugFix 题 BUG_08“嵌套工作流依赖与重试编排修复”。该题要求修复软硬依赖失败级联的静默缺陷，并在 4000 节点、800 个带一次重试的链式工作流上满足 0.7 秒红线。DeepSeek-V4.1-Flash、MiniMax-M4、Gemini 4 Neon、GLM-5.4、Hunyuan 4、Kimi K3.1 Pro 的基础与边界断言全部通过，但性能均失败（2.30～4.18 秒，为红线 3～6 倍）；根因是保留每 tick 扫描全部节点的 O(n) 查找并叠加全量跳过传播，复杂度退化为 O(n²)。GPT-6.3 Astra 与 Step-5 改用堆与反向依赖增量更新，仅耗时 0.022 秒与 0.027 秒。

二是 Adversarial 题 ADV_03“异步公平读写锁”，仅 GLM-5.4 边界用例失败，基础与性能均通过。测试在读者持锁时取消排队写者，释放读锁后要求排队读者获锁。GLM-5.4 将 `fut.done()` 视作已获授权，在 `await fut` 抛出 CancelledError 后未移出已取消写者元组；随后 `_grant_waiters` 仍视其为活跃写者，在读者归零时错误置位 `_writer=True` 并返回，使读者永远无法唤醒。其余模型均正确区分两种取消情形并清理队首。

此外，ENG_04 限流器 3 个模型失败（DeepSeek-V4.1-Flash 漏写 `remaining_tenant` 触发 KeyError，GLM-5.4 与 Step-5 断言不一致）；ADV_07 路径穿越校验 3 个模型在符号链接环、硬链接悬空或隐式目录冲突等边界失败。边界语义、并发取消与复杂度预算已成主要区分点。

## 4 工程选型建议与研究局限性

### 4.1 分层路由与混合编排建议

按任务价值与延迟预算分层路由：高价值攻坚任务优先 GPT-6.3 Astra（40/40，20.75 秒/题）；在线场景优先 Gemini 4 Neon（39/40，15.72 秒/题），性能敏感题需追加复杂度检查与超时门禁。国产模型可按题型互补：Hunyuan 4（92.5%）与 Kimi K3.1 Pro（92.5%）适合组合；MiniMax-M4（95.0%）适合正确率优先、可容忍 69.47 秒/题；DeepSeek-V4.1-Flash（92.5%）平均 55.08 秒/题，适合离线批处理；GLM-5.4 与 Step-5 宜作辅助补强。编排上可采用“难度预判—模型路由—测试门禁—交叉复核”流水线，以语法、边界、性能门禁与双模型差分测试降低边界盲区。

### 4.2 研究局限性

本文仍存在以下局限。第一，题库为 40 道单文件纯标准库中文题，与仓库级工程和框架生态仍有距离。第二，评测采用单轮 Pass@1，无多轮修复或工具调用，未报告 Pass@3；单题占 2.5 个百分点，同分模型需结合多维画像判断。第三，部分模型无法设 temperature=0 或 top_p，实际用默认参数；总用时为整轮实际作答时长，仅 GPT-6.3 Astra 与 DeepSeek-V4.1-Flash 保留逐题延迟与 Token，其余模型仅有整轮总用时；E_i 受并发策略与接口限流影响，并非严格同条件纯推理延迟。第四，静态检查仅反映风格与常见缺陷；第五，结果仅代表 2026 年 12 月快照，原创重构与核验可降低污染，但无法排除相似题型接触。

## 5 结语

本文面向主流大语言模型的 Python 编程能力，构建了含 40 道原创高难中文题、本文评测脚手架与隔离沙箱判分器的多维自动化评测体系，并在 8 个模型、320 份真实作答上完成实证分析。头部模型在语法与基础功能上的差距已明显收窄：GPT-6.3 Astra 以 40/40 全部通过，Gemini 4 Neon 以 97.5% 通过率和 15.72 秒/题构成速度—质量前沿；国产模型各有偏科，失败集中于性能红线、边界条件与运行时异常。六维百分制、错误归因、用时与静态检查相结合，比单一通过率更能刻画工程可用性。后续将扩展至仓库级任务与多轮修复场景。

## 参考文献

[1] CHEN M, TWOREK J, JUN H, et al. Evaluating large language models trained on code: arXiv:2107.03374[R]. 2021.

[2] AUSTIN J, ODENA A, NYE M, et al. Program synthesis with large language models: arXiv:2108.07732[R]. 2021.

[3] JIMENEZ C E, YANG J, WETTIG A, et al. SWE-bench: Can language models resolve real-world GitHub issues?[C]//Proceedings of the Twelfth International Conference on Learning Representations (ICLR). 2024.

[4] LIU J, XIA C S, WANG Y, et al. Is your code generated by ChatGPT really correct? Rigorous evaluation of large language models for code generation[C]//Advances in Neural Information Processing Systems 36 (NeurIPS 2023). 2023.

[5] CASSANO F, GOUWAR J, NGUYEN D, et al. MultiPL-E: A scalable and polyglot approach to benchmarking neural code generation[J]. IEEE Transactions on Software Engineering, 2023, 49(7): 3675-3691. DOI:10.1109/TSE.2023.3267446.

[6] JAIN N, HAN K, GU A, et al. LiveCodeBench: Holistic and contamination free evaluation of large language models for code[C]//Proceedings of the Thirteenth International Conference on Learning Representations (ICLR). 2025.

[7] LAI Y, LI C, WANG Y, et al. DS-1000: A natural and reliable benchmark for data science code generation[C]//Proceedings of the 40th International Conference on Machine Learning (ICML). 2023.

[8] DU X, LIU M, WANG K, et al. ClassEval: A manually-crafted benchmark for evaluating LLMs on class-level code generation: arXiv:2308.01861[R]. 2023.

[9] ZHUO T Y, VU M C, CHIM J, et al. BigCodeBench: Benchmarking code generation with diverse function calls and complex instructions[C]//Proceedings of the Thirteenth International Conference on Learning Representations (ICLR). 2025.

[10] LIU T, XU C, MCAULEY J. RepoBench: Benchmarking repository-level code auto-completion systems[C]//Proceedings of the Twelfth International Conference on Learning Representations (ICLR). 2024.

[11] BROWN T B, MANN B, RYDER N, et al. Language models are few-shot learners[C]//Advances in Neural Information Processing Systems 33 (NeurIPS 2020). 2020: 1877-1901.

[12] NIJKAMP E, PANG B, HAYASHI H, et al. CodeGen: An open large language model for code with multi-turn program synthesis[C]//Proceedings of the Eleventh International Conference on Learning Representations (ICLR). 2023.

[13] LI R, ALLAL L B, ZI Y, et al. StarCoder: may the source be with you![J]. Transactions on Machine Learning Research, 2023.

[14] OpenAI. GPT-4 technical report: arXiv:2303.08774[R]. 2023.

[15] 董益宏, 姜雪, 钱家如, 等. 基于大语言模型智能体的代码生成综述[J]. 软件学报, 2026, 37(8): 3089-3115. DOI:10.13328/j.cnki.jos.007593.

[16] 李岩, 杨文章, 张翼, 等. 基于大语言模型的模糊测试研究综述[J]. 软件学报, 2025, 36(6): 2404-2431. DOI:10.13328/j.cnki.jos.007323.

作者简介：王子睿（200×—），男，××省××市人，本科在读，主要研究方向为软件工程与大语言模型应用。
